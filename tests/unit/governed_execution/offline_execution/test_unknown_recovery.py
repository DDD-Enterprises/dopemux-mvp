"""Offline recovery proofs. Each fixture starts in a new, empty private directory."""

import json
import os
from contextlib import closing
from hashlib import sha256
from pathlib import Path
import sqlite3
import stat
import subprocess
import sys
import tempfile
import threading
import unittest
from unittest.mock import patch

REPO = Path(__file__).resolve().parents[4]
SOURCE = REPO / 'src'
if __name__ == '__main__':
    sys.path.insert(0, str(SOURCE))

from dopemux.governed_execution.offline_execution import local_journal as journal
from dopemux.governed_execution.offline_execution.recovery_contracts import (
    AUTHORITY_EVENT, SETTLEMENT_EVENT, EFFECT, FIXTURE_NAMESPACE, SCHEMA, AuthorityView,
    Command, LocalHold, OriginalResult, ProducerReceipt, canonical, capture_bytes, digest,
)
from dopemux.governed_execution.offline_execution.recovery_host_adapter import RecoveryHostAdapter


def origins():
    names = ('dopemux', 'dopemux.governed_execution', 'dopemux.governed_execution.offline_execution',
             *(f'dopemux.governed_execution.offline_execution.{m}' for m in
               ('recovery_contracts', 'local_journal', 'recovery_host_adapter')))
    observed = {}
    for name in names:
        module = sys.modules[name]
        base = SOURCE.joinpath(*name.split('.'))
        if module.__file__ is None:
            if list(module.__path__) != [str(base)]:
                raise AssertionError((name, list(module.__path__)))
            observed[name] = str(base)
        else:
            path = Path(module.__file__).resolve()
            if path not in (base / '__init__.py', base.with_suffix('.py')):
                raise AssertionError((name, path))
            observed[name] = str(path)
    return observed

ISSUER = 'SYNTHETIC:issuer'
CALLER = 'SYNTHETIC:controller'
PRODUCER = 'SYNTHETIC:producer'
INSTANCE = 'SYNTHETIC:producer-instance'
LEASE = 'SYNTHETIC:lease'
ORIGINAL_AUTH = 'SYNTHETIC:original-authority'


class Boundary:
    """Capabilities authorize exact bytes and are scoped to a purpose."""
    def __init__(self):
        self.decisions = {}
        self.requests = {}
        self.current = None
        self.original = None
        self.time = 100
        self.before_current = lambda: None

    def authenticate_decision(self, evidence, raw):
        record = self.decisions.get(evidence)
        return record[1] if record is not None and record[0] == raw else None

    def authenticate_submitter(self, evidence, request):
        record = self.requests.get(evidence)
        return record[1] if record is not None and record[0] == request else None

    def current_authority(self, binding_digest):
        self.before_current()
        return self.current[1] if self.current is not None and self.current[0] == binding_digest else None

    def lookup_original(self, command):
        return self.original[1] if self.original is not None and self.original[0] == command.raw else None

    def now(self):
        return self.time


class Fixture:
    def make_command(self, suffix='original'):
        return Command.create(
            kind='commit', command_id=f'SYNTHETIC:command-{suffix}', workstream_id='SYNTHETIC:workstream',
            stage_id='SYNTHETIC:stage', operation_id=f'SYNTHETIC:operation-{suffix}',
            submission_id='SYNTHETIC:submission', attempt_id=f'SYNTHETIC:attempt-{suffix}',
            allocation_id='SYNTHETIC:allocation', domain='private_local.v1', ordinal=1,
            target=str(self.directory / 'never-executed'), owner_epoch=1, fence=1, scope_digest='a' * 64,
            payload={'protocol': 'private_local.v1', 'action': 'release_index', 'family_id': f'SYNTHETIC:family-{suffix}',
                     'expected_revision': 1, 'source_digest': 'a' * 64, 'input_digest': 'a' * 64,
                     'output_digest': 'a' * 64, 'runtime_digest': 'a' * 64,
                     'max_attempts': 1, 'retries': 0, 'provider_calls': 0},
        )

    def make_receipts(self):
        data = self.command.data
        lineage = {key: data[key] for key in (
            'workstream_id', 'stage_id', 'operation_id', 'submission_id', 'attempt_id', 'allocation_id', 'owner_epoch',
        )}
        return [
            ProducerReceipt(canonical({
                **lineage, 'schema_version': 'operation_protocol.v1', 'receipt_id': f'SYNTHETIC:{kind}',
                'producer': PRODUCER, 'producer_instance': INSTANCE, 'auth_ref': ORIGINAL_AUTH, 'kind': kind,
                'occurred_at': 90, 'observed_at': 91, 'clock_domain': 'SYNTHETIC:clock',
                'evidence_refs': ['SYNTHETIC:evidence'],
                'payload': {'protocol': 'private_local.v1', 'command_digest': self.command.digest,
                            'result_digest': digest(self.result), 'effect_ordinal': 1,
                            'effect_id': data['operation_id'] + ':effect'},
            }))
            for kind in ('effect_committed', 'result')
        ]

    def decision(self, *, binding=None, **changes):
        binding = self.binding if binding is None else binding
        return {'schema': SCHEMA, 'binding': binding, 'binding_digest': digest(binding),
                'revision': 1, 'predecessor': None, 'decision': 'issue',
                'not_before': 90, 'expires_at': 110, **changes}

    def decision_evidence(self, raw, issuer=ISSUER):
        capability = object()
        self.boundary.decisions[capability] = (raw, issuer)
        return capability

    def request_evidence(self, purpose, revision=None, *, caller=CALLER, command=None, address=None):
        capability = object()
        request = canonical({
            'schema': 'private.host-recovery-request.fixture.v1', 'purpose': purpose,
            'binding_digest': digest(self.binding), 'journal': str(self.path), 'namespace': FIXTURE_NAMESPACE,
            'command_digest': (command or self.command).digest, 'sealed_digest': address or self.address,
            'revision_digest': revision,
        })
        self.boundary.requests[capability] = (request, caller)
        return capability

    def __init__(self, directory, *, seed=False, claimed=False, identity=None):
        self.directory = Path(directory)
        self.path = self.directory / 'journal.sqlite'
        self.command = self.make_command()
        self.result = {'proof_sha256': 'b' * 64, 'summary': 'original synthetic result'}
        self.receipts = self.make_receipts()
        self.writer = {'generation': 1, 'edition_digest': 'e' * 64, 'dependency_digest': 'd' * 64,
                       'project_digest': 'c' * 64, 'schema': journal.WRITER_SCHEMA}
        seal_file = self.directory / 'original.seal'
        if seed:
            if list(self.directory.iterdir()):
                raise AssertionError('expected an empty disposable fixture directory')
            self.seed_claim(claimed)
            info = self.path.stat()
            identity = (info.st_dev, info.st_ino)
            with seal_file.open('xb') as f:
                f.write(capture_bytes(FIXTURE_NAMESPACE, self.command, self.receipts, self.result, 1))
                f.flush()
                os.fsync(f.fileno())
        self.raw = seal_file.read_bytes()
        self.address = sha256(self.raw).hexdigest()
        self.boundary = Boundary()
        self.boundary.original = (self.command.raw, OriginalResult(PRODUCER, INSTANCE, self.raw))
        self.db = journal.LocalJournal(self.path, FIXTURE_NAMESPACE, fixture_root=self.directory,
                                       file_identity=identity, writer=self.writer.copy())
        self.adapter = RecoveryHostAdapter(self.db, self.boundary)
        d = self.command.data
        self.binding = {
            'namespace': FIXTURE_NAMESPACE, 'journal': str(self.path), 'effect': EFFECT,
            'action': d['payload']['action'], 'command_digest': self.command.digest,
            'operation_id': d['operation_id'], 'family_id': d['payload']['family_id'],
            'attempt_id': d['attempt_id'], 'owner_epoch': d['owner_epoch'],
            'issuer': ISSUER, 'caller': CALLER, 'producer': PRODUCER, 'producer_instance': INSTANCE,
            'sealed_digest': self.address, 'writer_generation': 1, 'fence': 1,
            'lease': LEASE, 'lease_expires_at': 120,
        }
        self.issue = digest(self.decision())
        self.boundary.current = (digest(self.binding), AuthorityView(self.issue, LEASE))

    def seed_claim(self, claimed):
        # Construct ordinary archived journal rows directly. The recovery adapter
        # only has an existing-journal open path and cannot manufacture a fixture.
        with closing(sqlite3.connect(self.path)) as db, db:
            db.execute('BEGIN IMMEDIATE')
            db.execute(f'PRAGMA application_id={journal.APPID}')
            for sql in journal.SCHEMA_SQL:
                db.execute(sql)
            meta = journal.initial_metadata()
            db.executemany('INSERT INTO metadata VALUES(?,?)',
                           [(k, canonical(v).decode()) for k, v in meta.items()])
            identity = {'schema': 'private.execution-inputs.v1', 'initial_metadata': meta,
                        'pins': journal.source_pins(), 'history': 'FULL_FROM_EMPTY', 'authority': 'NONE'}
            db.execute('INSERT INTO execution_identity VALUES(1,?,?)', (canonical(identity).decode(), digest(identity)))
            db.execute('INSERT INTO execution_head VALUES(1,0,?)', (journal.ZERO,))
            self.writer_accept(db, self.writer)
            before = journal.projection(db)['metadata']
            d = self.command.data
            db.execute("INSERT INTO operations VALUES(?,?,?,?,?,?,'CLAIMED',NULL,NULL)",
                       (d['operation_id'], d['payload']['family_id'], d['attempt_id'], self.command.raw.decode(),
                        self.command.digest, ORIGINAL_AUTH))
            self.log_event(db, 'claim', {'command': self.command, 'auth_ref': ORIGINAL_AUTH, 'request': None},
                           before, self.writer)
            if not claimed:
                before = journal.projection(db)['metadata']
                db.execute("UPDATE operations SET state='UNKNOWN',reason='synthetic lost acknowledgment'")
                self.log_event(db, 'unknown', {'command': self.command, 'reason': 'synthetic lost acknowledgment'},
                               before, self.writer)

    @staticmethod
    def log_event(db, kind, parameters, before, writer):
        if kind != 'start':
            db.execute("UPDATE metadata SET value=? WHERE key='revision'", (str(before['revision'] + 1),))
        seq, previous = db.execute('SELECT sequence,chain_digest FROM execution_head').fetchone()
        seq += 1
        event = {'source_pins': journal.source_pins(), 'kind': kind, 'parameters': journal.pack(parameters),
                 'control_context': before, 'writer_handle': writer, 'after_projection_digest': digest(journal.projection(db))}
        address = digest(event)
        chain = digest({'sequence': seq, 'previous': previous, 'input_digest': address})
        db.execute('INSERT INTO execution_inputs VALUES(?,?,?,?,?,?)',
                   (seq, kind, address, previous, chain, canonical(event).decode()))
        db.execute('UPDATE execution_head SET sequence=?,chain_digest=?', (seq, chain))

    def writer_accept(self, db, writer):
        before = journal.projection(db)['metadata']
        params = {'edition_digest': writer['edition_digest'], 'dependency_digest': writer['dependency_digest'],
                  'project_digest': writer['project_digest'], 'expected_generation': before['writer_generation'],
                  'expected_revision': before['revision'], 'source_ref': 'SYNTHETIC:writer',
                  'observed_schema': writer['schema']}
        updates = {'writer_generation': writer['generation'], 'writer_edition': params['edition_digest'],
                   'writer_dependencies': params['dependency_digest'], 'writer_project': params['project_digest'],
                   'writer_source': params['source_ref']}
        db.executemany('UPDATE metadata SET value=? WHERE key=?',
                       [(canonical(v).decode(), k) for k, v in updates.items()])
        self.log_event(db, 'writer_accept', params, before, None)

    def control(self, **changes):
        with closing(sqlite3.connect(self.path)) as db, db:
            db.execute('BEGIN IMMEDIATE')
            before = journal.projection(db)['metadata']
            update = {'fence': before['fence'], 'revoked': False, 'retired': False, **changes}
            db.executemany('UPDATE metadata SET value=? WHERE key=?',
                           [(canonical(v).decode(), k) for k, v in update.items()])
            self.log_event(db, 'set_control', {**update, 'expected_revision': before['revision']}, before, self.writer)

    def admit(self, value=None):
        raw = canonical(self.decision() if value is None else value)
        return self.adapter.admit(self.command, raw, evidence=self.decision_evidence(raw))

    def revoke(self):
        return self.admit(self.decision(decision='revoke', revision=2, predecessor=self.issue))

    def recover(self, *, reconcile=False, **changes):
        submit = self.adapter.reconcile if reconcile else self.adapter.submit
        params = dict(command=self.command, raw=self.raw, revision_digest=self.issue,
                      evidence=self.request_evidence('settle', self.issue), read_evidence=self.request_evidence('lookup'))
        return submit(**{**params, **changes})

    def query(self, sql):
        with closing(sqlite3.connect(self.path.as_uri() + '?mode=ro', uri=True)) as db:
            return db.execute(sql).fetchall()

    def counts(self):
        return {
            'state': self.query('SELECT state FROM operations')[0][0],
            'settlements': self.query("SELECT count(*) FROM execution_inputs WHERE kind='host_late_complete'")[0][0],
            'claims': self.query("SELECT count(*) FROM execution_inputs WHERE kind='claim'")[0][0],
            'starts': self.query("SELECT count(*) FROM execution_inputs WHERE kind='start'")[0][0],
            'facts': self.query('SELECT count(*) FROM facts')[0][0],
        }


def snapshot(directory):
    """Include inode, mode, link count, size, mtime and ctime of the directory and all entries."""
    def entry(path):
        s = path.lstat()
        data = sha256(path.read_bytes()).hexdigest() if stat.S_ISREG(s.st_mode) else None
        return s.st_dev, s.st_ino, s.st_mode, s.st_nlink, s.st_size, s.st_mtime_ns, s.st_ctime_ns, data
    return {p.name: entry(p) for p in (directory, *directory.iterdir())}


def assured_refusal(call):
    try:
        call()
    except LocalHold as exc:
        if exc.args == ('RECOVERY_REFUSED',) and exc.__context__ is None:
            return
        raise AssertionError('observable denial detail') from exc
    raise AssertionError('expected RECOVERY_REFUSED')


class RecoveryTests(unittest.TestCase):
    def fixture(self, **options):
        try:
            tmp = tempfile.TemporaryDirectory(dir=REPO, prefix='.c1-fixture-')
        except OSError as exc:
            self.skipTest(f'disposable fixture unavailable: {exc}')
        self.addCleanup(tmp.cleanup)
        return Fixture(tmp.name, seed=True, **options)

    def refused(self, f, call):
        before = snapshot(f.directory)
        directory_before = f.directory.stat()
        assured_refusal(call)
        directory_after = f.directory.stat()
        self.assertEqual(directory_before, directory_after)
        self.assertEqual(directory_before.st_atime_ns, directory_after.st_atime_ns)
        self.assertEqual(snapshot(f.directory), before)

    def test_import_origins(self):
        print(json.dumps({'pid': os.getpid(), 'origins': origins()}), flush=True)

    def test_duplicate_same_bytes_one_settlement(self):
        f = self.fixture()
        self.assertEqual(f.admit(), f.issue)
        issued = snapshot(f.directory)
        self.assertEqual(f.admit(), f.issue)
        self.assertEqual(snapshot(f.directory), issued)
        self.assertEqual(f.recover(), f.raw)
        settled = snapshot(f.directory)
        self.assertEqual(f.recover(), f.raw)
        self.assertEqual(f.recover(reconcile=True), f.raw)
        self.assertEqual(f.adapter.lookup(f.command, f.address, evidence=f.request_evidence('lookup')), f.raw)
        self.assertEqual(snapshot(f.directory), settled)
        self.assertEqual(f.counts(), dict(state='COMPLETE', settlements=1, facts=2, starts=0, claims=1))
        self.assertCountEqual(f.query('SELECT raw FROM facts'), [(r.raw.decode(),) for r in f.receipts])
        self.assertEqual(f.query('SELECT kind FROM lifecycle ORDER BY sequence'),
                         [('LATE_RESULT_RECONCILED',), ('RESULT_RECORDED',), ('RETURN_READY',)])

    def test_receipt_denials_identical_before_and_after_settlement(self):
        f = self.fixture()
        f.admit()
        for settled in (False, True):
            if settled:
                f.recover()
            for cmd, address, evidence in (
                (f.command, f.address, object()),
                (f.command, f.address, f.request_evidence('settle', f.issue)),
                (f.command, f.address, f.request_evidence('lookup', caller=ISSUER)),
                (f.make_command('other'), f.address, f.request_evidence('lookup')),
                (f.command, '0' * 64, f.request_evidence('lookup')),
            ):
                with self.subTest(settled=settled, address=address):
                    self.refused(f, lambda: f.adapter.lookup(cmd, address, evidence=evidence))
            self.refused(f, lambda: f.recover(reconcile=True, read_evidence=object()))
            self.refused(f, lambda: f.recover(raw=f.raw + b' '))
            self.refused(f, lambda: f.recover(reconcile=True, revision_digest='1' * 64))
            self.refused(f, lambda: f.recover(reconcile=True, command=f.make_command('other')))

    def test_conflicting_seal_with_exact_request_evidence(self):
        f = self.fixture()
        f.admit()
        conflicting = json.loads(f.raw)
        conflicting['result']['summary'] = 'conflicting outcome'
        raw = canonical(conflicting)
        address = sha256(raw).hexdigest()
        for settled in (False, True):
            if settled:
                self.assertEqual(f.recover(), f.raw)
            self.refused(f, lambda: f.recover(
                reconcile=True, raw=raw, evidence=f.request_evidence('settle', f.issue, address=address),
                read_evidence=f.request_evidence('lookup', address=address)))
        self.assertEqual(f.recover(reconcile=True), f.raw)

    def test_an_issued_digest_does_not_qualify_foreign_or_malformed_facts(self):
        for scope, key, value in (
            ('seal', 'writer_generation', 2), ('seal', 'schema', 'other'),
            ('receipt', 'attempt_id', 'SYNTHETIC:other'), ('receipt', 'producer_instance', 'SYNTHETIC:other'),
            ('receipt', 'auth_ref', 'SYNTHETIC:other'), ('payload', 'result_digest', 'f' * 64),
            ('payload', 'effect_ordinal', True), ('seal', 'receipts', []),
        ):
            with self.subTest(scope=scope, field=key):
                f = self.fixture()
                modified = json.loads(f.raw)
                receipt = modified['receipts'][0]
                {'seal': modified, 'receipt': receipt, 'payload': receipt['payload']}[scope][key] = value
                f.raw = canonical(modified)
                f.address = sha256(f.raw).hexdigest()
                f.binding['sealed_digest'] = f.address
                f.boundary.original = (f.command.raw, OriginalResult(PRODUCER, INSTANCE, f.raw))
                f.issue = f.admit()
                f.boundary.current = (digest(f.binding), AuthorityView(f.issue, LEASE))
                self.refused(f, lambda: f.recover(reconcile=True))
                self.assertEqual(f.counts()['state'], 'UNKNOWN')

    def test_historical_receipt_after_revocation_requires_exact_lookup(self):
        f = self.fixture()
        f.admit()
        f.recover()
        f.revoke()
        f.boundary.original = None
        f.boundary.current = None
        before = snapshot(f.directory)
        self.assertEqual(f.recover(reconcile=True, evidence=None), f.raw)
        self.assertEqual(f.adapter.lookup(f.command, f.address, evidence=f.request_evidence('lookup')), f.raw)
        self.assertEqual(snapshot(f.directory), before)
        self.assertEqual(f.recover(evidence=None), f.raw)
        self.assertEqual(snapshot(f.directory), before)
        self.refused(f, lambda: f.recover(reconcile=True, read_evidence=f.request_evidence('settle', f.issue)))

    def test_issue_authentication_revision_and_scope(self):
        f = self.fixture()
        self.refused(f, f.recover)
        raw = canonical(f.decision())
        self.refused(f, lambda: f.adapter.admit(f.command, raw, evidence=f.decision_evidence(raw, issuer=CALLER)))
        for field, wrong in {
            'namespace': 'live', 'journal': '/other', 'effect': 'ordinary_complete', 'action': 'project_tests',
            'command_digest': 'b' * 64, 'operation_id': 'other', 'family_id': 'other', 'attempt_id': 'other',
            'owner_epoch': 2, 'writer_generation': True, 'fence': 2, 'caller': 'caller', 'lease_expires_at': 100,
        }.items():
            with self.subTest(field=field):
                self.refused(f, lambda: f.admit(f.decision(binding={**f.binding, field: wrong})))
        for changes in ({'extra': 'unknown'}, {'revision': True}, {'revision': 2}, {'decision': 'revoke'},
                        {'not_before': 110}, {'binding_digest': '0' * 64}):
            self.refused(f, lambda: f.admit(f.decision(**changes)))
        f.admit()
        self.refused(f, lambda: f.admit(f.decision(decision='revoke', revision=2, predecessor='0' * 64)))
        f.revoke()
        self.refused(f, lambda: f.admit(f.decision()))

    def test_current_grant_caller_clock_and_original_required(self):
        f = self.fixture()
        f.admit()
        self.refused(f, lambda: f.recover(evidence=f.request_evidence('lookup')))
        self.refused(f, lambda: f.recover(evidence=f.request_evidence('settle', f.issue, caller=ISSUER)))
        for time in (89, 110, 120, True):
            with patch.object(f.boundary, 'time', time):
                self.refused(f, f.recover)
        for current in (None, (digest(f.binding), AuthorityView(f.issue, 'SYNTHETIC:wrong')),
                        (digest(f.binding), AuthorityView('0' * 64, LEASE))):
            with patch.object(f.boundary, 'current', current):
                self.refused(f, lambda: f.recover(reconcile=True))
        for original in (None, OriginalResult(ISSUER, INSTANCE, f.raw),
                         OriginalResult(PRODUCER, INSTANCE, f.raw + b' ')):
            with patch.object(f.boundary, 'original', (f.command.raw, original)):
                self.refused(f, lambda: f.recover(reconcile=True))
        f.revoke()
        self.refused(f, lambda: f.recover(reconcile=True))

    def test_fence_retirement_revocation_and_writer_generation(self):
        for update in ({'fence': 2}, {'revoked': True}, {'retired': True}, {'generation': 2}):
            with self.subTest(update=update):
                f = self.fixture()
                f.admit()
                if 'generation' in update:
                    with closing(sqlite3.connect(f.path)) as db, db:
                        f.writer_accept(db, {**f.writer, **update})
                else:
                    f.control(**update)
                self.refused(f, lambda: f.recover(reconcile=True))

    def test_simulated_ambiguous_launch_stays_on_original_claim(self):
        # Simulate both durable observations at the launch boundary with fixture
        # rows only. No runner is invoked to produce either observation.
        for started in (False, True):
            with self.subTest(start_marker=started):
                f = self.fixture(claimed=True)
                op = f.command.data['operation_id']
                attempt = f.command.data['attempt_id']
                if started:
                    with closing(sqlite3.connect(f.path)) as db, db:
                        db.execute('BEGIN IMMEDIATE')
                        before = journal.projection(db)['metadata']
                        marker = {'attempt_id': attempt, 'at': 90,
                                  'phase': 'actual local executor entered before computation'}
                        db.execute("INSERT INTO lifecycle(operation,kind,raw) VALUES(?,'STARTED',?)",
                                   (op, canonical(marker).decode()))
                        f.log_event(db, 'start', {'command': f.command, 'now': 90, 'expires_at': 100}, before, f.writer)
                f.admit()
                self.refused(f, f.recover)
                self.refused(f, lambda: f.recover(reconcile=True))
                self.assertEqual(f.counts(), dict(state='CLAIMED', claims=1, starts=int(started), settlements=0, facts=0))
                self.assertEqual(f.query('SELECT attempt,intent FROM operations'), [(attempt, f.command.digest)])

    def test_missing_replaced_and_incompatible_journal_opens(self):
        f = self.fixture()
        f.admit()
        f.path.rename(f.directory / 'displaced.sqlite')
        for case in ('absent', 'directory', 'empty', 'corrupt', 'foreign', 'symlink', 'copy'):
            with self.subTest(case=case):
                if case == 'directory':
                    f.path.mkdir()
                elif case == 'empty':
                    f.path.touch()
                elif case == 'corrupt':
                    f.path.write_bytes(b'invalid database')
                elif case == 'foreign':
                    with closing(sqlite3.connect(f.path)) as db, db:
                        db.execute('CREATE TABLE foreign_table(x)')
                elif case == 'symlink':
                    f.path.symlink_to(f.directory / 'displaced.sqlite')
                elif case == 'copy':
                    f.path.write_bytes((f.directory / 'displaced.sqlite').read_bytes())
                self.refused(f, f.admit)
                self.refused(f, lambda: f.recover(reconcile=True))
                if case == 'directory':
                    f.path.rmdir()
                elif case != 'absent':
                    f.path.unlink()

    def test_unsupported_header_schema_namespace_links_and_sidecars(self):
        f = self.fixture()
        f.admit()
        with patch.object(f.db, 'namespace', 'production'):
            self.refused(f, f.recover)
        alias = f.directory / 'alias'
        os.link(f.path, alias)
        self.refused(f, f.recover)
        alias.unlink()
        for suffix in ('-wal', '-shm', '-journal'):
            sidecar = Path(str(f.path) + suffix)
            sidecar.write_bytes(b'preserve existing bytes')
            self.refused(f, lambda: f.recover(reconcile=True))
            sidecar.unlink()
        with closing(sqlite3.connect(f.path)) as db:
            db.execute('PRAGMA application_id=0')
        self.refused(f, f.admit)
        with closing(sqlite3.connect(f.path)) as db, db:
            db.execute(f'PRAGMA application_id={journal.APPID}')
            db.execute('CREATE TABLE unexpected(x)')
        self.refused(f, f.admit)
        with closing(sqlite3.connect(f.path)) as db:
            self.assertEqual(db.execute('PRAGMA journal_mode=WAL').fetchone(), ('wal',))
        self.assertFalse(Path(str(f.path) + '-shm').exists())
        self.refused(f, lambda: f.recover(reconcile=True))

    def test_indeterminate_history_or_projection(self):
        for sql in ("UPDATE execution_head SET chain_digest='bad'", "DELETE FROM operations",
                    "UPDATE metadata SET value='true' WHERE key='revision'",
                    "INSERT INTO lifecycle(operation,kind,raw) VALUES('other','RETURN_READY','{}')"):
            f = self.fixture()
            f.admit()
            with closing(sqlite3.connect(f.path)) as db, db:
                db.execute(sql)
            self.refused(f, lambda: f.recover(reconcile=True))

    def test_partial_settlement_rolls_back(self):
        f = self.fixture()
        f.admit()
        before = f.path.read_bytes()
        with patch.object(f.db, '_record', side_effect=sqlite3.OperationalError('synthetic append failure')):
            assured_refusal(f.recover)
        self.assertEqual(f.path.read_bytes(), before)
        self.assertEqual(f.counts(), dict(state='UNKNOWN', claims=1, starts=0, settlements=0, facts=0))

    def test_commit_exception_before_and_after_durability(self):
        for durable in (False, True):
            with self.subTest(durable=durable):
                f = self.fixture()
                f.admit()

                def lost(db):
                    if durable:
                        db.execute('COMMIT')
                    raise sqlite3.OperationalError('synthetic commit outcome unknown')

                with patch.object(journal, '_commit', lost), self.assertRaises(journal.CommitUncertain):
                    f.recover()
                self.assertEqual(f.counts()['settlements'], int(durable))
                before = snapshot(f.directory)
                self.assertEqual(f.recover(reconcile=True), f.raw)
                if durable:
                    self.assertEqual(snapshot(f.directory), before)
                self.assertEqual(f.counts(), dict(state='COMPLETE', claims=1, starts=0, settlements=1, facts=2))

    def test_competing_reconciler_and_revoker_wait_for_commit(self):
        for contender in ('reconcile', 'revoke'):
            with self.subTest(contender=contender):
                self.compete(contender)

    def compete(self, contender):
        f = self.fixture()
        f.admit()
        entered, release, waiting = threading.Event(), threading.Event(), threading.Event()
        connect = sqlite3.connect
        results = {}

        def pause():
            entered.set()
            if not release.wait(5):
                raise AssertionError('race timed out')

        def traced(*args, **kwargs):
            db = connect(*args, **kwargs)
            if threading.current_thread() is second:
                db.set_trace_callback(lambda sql: waiting.set() if sql == 'BEGIN IMMEDIATE' else None)
            return db

        def run(key, action):
            try:
                results[key] = action()
            except Exception as exc:
                results[key] = exc

        f.boundary.before_current = pause
        def reconcile():
            return f.recover(reconcile=True)

        first = threading.Thread(target=run, args=('first', reconcile))
        second = threading.Thread(target=run, args=('second', f.revoke if contender == 'revoke' else reconcile))
        with patch.object(journal.sqlite3, 'connect', traced):
            first.start()
            try:
                self.assertTrue(entered.wait(5))
                second.start()
                self.assertTrue(waiting.wait(5))
                with closing(connect(f.path, timeout=0)) as db:
                    with self.assertRaisesRegex(sqlite3.OperationalError, 'locked'):
                        db.execute('BEGIN IMMEDIATE')
            finally:
                release.set()
                first.join(5)
                if second.ident is not None:
                    second.join(5)
        self.assertEqual(results['first'], f.raw)
        if contender == 'revoke':
            self.assertEqual(results['second'], digest(f.decision(decision='revoke', revision=2, predecessor=f.issue)))
            self.assertEqual(f.query('SELECT kind FROM execution_inputs ORDER BY sequence DESC LIMIT 2'),
                             [(AUTHORITY_EVENT,), (SETTLEMENT_EVENT,)])
        else:
            self.assertEqual(results['second'], f.raw)
        self.assertEqual(f.counts()['settlements'], 1)
        self.assertEqual(f.counts()['facts'], 2)

    def test_close_error_after_commit_preserves_uncertainty(self):
        f = self.fixture()
        self.assertEqual(f.admit(), f.issue)
        connect = sqlite3.connect

        class CloseAfterCommit:
            def __init__(self, connection):
                self.connection = connection

            def __getattr__(self, name):
                return getattr(self.connection, name)

            def close(self):
                wrote_and_committed = self.connection.total_changes > 0 and not self.connection.in_transaction
                self.connection.close()
                if wrote_and_committed:
                    raise sqlite3.OperationalError('synthetic close failure after commit')

        with patch.object(journal.sqlite3, 'connect',
                          lambda *args, **kwargs: CloseAfterCommit(connect(*args, **kwargs))):
            with self.assertRaisesRegex(journal.CommitUncertain, '^RECONCILE_ORIGINAL_ATTEMPT$'):
                f.recover()

        settled = f.counts()
        self.assertEqual(settled['state'], 'COMPLETE')
        self.assertEqual(settled['settlements'], 1)
        self.assertEqual(f.recover(reconcile=True), f.raw)
        self.assertEqual(f.counts(), settled)

    def test_fresh_process_commit_before_acknowledgment(self):
        self.restart_case('committed', 'eligible')

    def test_fresh_process_seal_before_commit(self):
        for disposition in ('eligible', 'revoked', 'expired', 'fenced', 'indeterminate'):
            with self.subTest(disposition=disposition):
                self.restart_case('sealed', disposition)

    def restart_case(self, crash, disposition):
        # Only this test driver is launched. Each subprocess has a fresh import
        # graph, isolated Python and the same explicit, disposable fixture.
        with tempfile.TemporaryDirectory(dir=REPO, prefix='.c1-restart-') as name:
            argv = [sys.executable, '-IBS', str(Path(__file__).resolve()), '--probe', name]
            first = subprocess.run([*argv, crash], capture_output=True, text=True, timeout=15)
            self.assertEqual(first.returncode, 71, first.stderr)
            prior = json.loads(first.stdout)
            dev, ino = prior['identity']
            cold = subprocess.run([*argv, 'cold', disposition, str(dev), str(ino)],
                                  capture_output=True, text=True, timeout=15)
            self.assertEqual(cold.returncode, 0, cold.stderr)
            after = json.loads(cold.stdout)
            self.assertEqual(len({os.getpid(), prior['pid'], after['pid']}), 3)
            self.assertEqual(prior['origins'], origins())
            self.assertEqual(after['origins'], origins())
            self.assertEqual(prior['seal'], after['seal'])
            self.assertTrue(after['begin_immediate'])
            self.assertEqual(after['wrote'], crash == 'sealed' and disposition == 'eligible')
            self.assertTrue(prior['entered_commit'])
            self.assertEqual(after['counts']['claims'], 1)
            self.assertEqual(after['counts']['starts'], 0)
            self.assertEqual(after['before']['settlements'], int(crash == 'committed'))
            self.assertEqual(after['before']['state'], 'COMPLETE' if crash == 'committed' else 'UNKNOWN')
            self.assertEqual(after['unchanged'], crash == 'committed' or disposition != 'eligible')
            if disposition == 'eligible':
                self.assertEqual(after['receipt'], prior['seal'])
                self.assertEqual(after['counts'], dict(state='COMPLETE', claims=1, starts=0, settlements=1, facts=2))
            else:
                self.assertIsNone(after['receipt'])
                self.assertEqual(after['counts'], dict(state='UNKNOWN', claims=1, starts=0, settlements=0, facts=0))
            print(json.dumps({'crash': crash, 'authority': disposition, 'origin_pid': prior['pid'],
                              **{k: v for k, v in after.items() if k not in ('origins', 'identity')}}), flush=True)


def restart_probe(directory, phase, *args):
    directory = Path(directory)
    if (directory.resolve(strict=True) != directory or directory.parent != REPO
            or not directory.name.startswith('.c1-restart-') or directory.stat().st_mode & 0o077):
        raise ValueError('disposable test directory required')
    if phase in ('committed', 'sealed') and not args:
        f = Fixture(directory, seed=True)
        f.admit()
        witness = dict(pid=os.getpid(), identity=f.db.file_identity, seal=f.address, origins=origins())

        def cut_at_commit(db):
            if not db.in_transaction or f.path.stat().st_ino != f.db.file_identity[1]:
                raise AssertionError('expected original settlement transaction')
            witness['entered_commit'] = True
            if phase == 'sealed':
                raise sqlite3.OperationalError('synthetic COMMIT failure before durability')
            db.execute('COMMIT')
            print(json.dumps(witness), flush=True)
            os._exit(71)  # no return from submit or controller acknowledgment

        try:
            with patch.object(journal, '_commit', cut_at_commit):
                f.recover()
        except journal.CommitUncertain:
            if phase != 'sealed':
                raise
            print(json.dumps(witness), flush=True)
            os._exit(71)  # seal survives loss of the uncommitted transaction
        raise AssertionError('expected commit cut')
    if phase != 'cold' or len(args) != 3:
        raise ValueError('unrecognized proof phase')
    disposition, dev, ino = args
    f = Fixture(directory, identity=(int(dev), int(ino)))
    if disposition == 'revoked':
        f.revoke()
    elif disposition == 'expired':
        f.boundary.time = 110
    elif disposition == 'fenced':
        f.control(fence=2)
    elif disposition == 'indeterminate':
        f.boundary.current = None
    elif disposition != 'eligible':
        raise ValueError('unrecognized proof disposition')
    before = f.counts()
    files = snapshot(f.directory)
    statements = []
    connect = sqlite3.connect

    def traced(*args, **kwargs):
        db = connect(*args, **kwargs)
        db.set_trace_callback(statements.append)
        return db

    with patch.object(journal.sqlite3, 'connect', traced):
        if disposition == 'eligible':
            receipt = sha256(f.recover(reconcile=True)).hexdigest()
        else:
            assured_refusal(lambda: f.recover(reconcile=True))
            receipt = None
    print(json.dumps({'pid': os.getpid(), 'origins': origins(), 'seal': f.address, 'receipt': receipt,
                      'begin_immediate': 'BEGIN IMMEDIATE' in statements,
                      'wrote': any(sql.startswith(('INSERT', 'UPDATE', 'DELETE')) for sql in statements),
                      'before': before, 'counts': f.counts(), 'unchanged': files == snapshot(f.directory)}))


if __name__ == '__main__':
    if sys.argv[1:2] == ['--probe']:
        restart_probe(*sys.argv[2:])
    else:
        unittest.main(verbosity=2)
