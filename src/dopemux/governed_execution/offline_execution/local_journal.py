"""Open-only subset of the local journal for serialized fixture recovery."""

import json
import os
import sqlite3
import stat
from contextlib import contextmanager
from hashlib import sha256
from pathlib import Path

from .recovery_contracts import (
    AUTHORITY_EVENT, SETTLEMENT_EVENT, FIXTURE_NAMESPACE, PROTOCOL,
    Command, LocalHold, ProducerReceipt, RecoveryHistory, canonical, check_control,
    decode, digest, hash_address, identifier, integer, sealed_result, validate_command,
)

APPID = 1212952387
ZERO = '0' * 64
WRITER_SCHEMA = 'private_local.v1+return.v1'
SCHEMA_SQL = (
    'CREATE TABLE requests(request_id TEXT PRIMARY KEY,raw TEXT NOT NULL,obligation_ref TEXT NOT NULL,occurrence INTEGER NOT NULL,operation TEXT NOT NULL)',
    'CREATE TABLE lifecycle(sequence INTEGER PRIMARY KEY,operation TEXT NOT NULL,kind TEXT NOT NULL,raw TEXT NOT NULL,UNIQUE(operation,kind,raw))',
    'CREATE TABLE metadata(key TEXT PRIMARY KEY,value TEXT NOT NULL)',
    'CREATE TABLE operations(operation TEXT PRIMARY KEY,family TEXT UNIQUE NOT NULL,attempt TEXT UNIQUE NOT NULL,command TEXT NOT NULL,intent TEXT NOT NULL,auth_ref TEXT NOT NULL,state TEXT NOT NULL,result TEXT,reason TEXT)',
    'CREATE TABLE facts(digest TEXT PRIMARY KEY,identity TEXT UNIQUE NOT NULL,operation TEXT NOT NULL,raw TEXT NOT NULL)',
)
_RETURN_TABLES={'return_subscriptions','return_events','return_observations'}
SCHEMA_SQL += (
 'CREATE TABLE return_subscriptions(recipient TEXT NOT NULL,generation INTEGER NOT NULL,raw TEXT NOT NULL,PRIMARY KEY(recipient,generation))',
 'CREATE TABLE return_events(event_id TEXT PRIMARY KEY,operation TEXT NOT NULL,revision INTEGER NOT NULL,recipient TEXT NOT NULL,generation INTEGER NOT NULL,kind TEXT NOT NULL,raw TEXT NOT NULL)',
 'CREATE TABLE return_observations(event_id TEXT NOT NULL,stage TEXT NOT NULL,attempt INTEGER NOT NULL,raw TEXT NOT NULL,PRIMARY KEY(event_id,stage,attempt))',
 *tuple(f"CREATE TRIGGER {table}_no_{op.lower()} BEFORE {op} ON {table} BEGIN SELECT RAISE(ABORT,'IMMUTABLE_RETURN_RECORD');END" for table in sorted(_RETURN_TABLES) for op in ['UPDATE','DELETE']),
)
SCHEMA_SQL += (
 'CREATE TABLE execution_identity(singleton INTEGER PRIMARY KEY CHECK(singleton=1),raw TEXT NOT NULL,digest TEXT NOT NULL)',
 'CREATE TABLE execution_head(singleton INTEGER PRIMARY KEY CHECK(singleton=1),sequence INTEGER NOT NULL,chain_digest TEXT NOT NULL)',
 'CREATE TABLE execution_inputs(sequence INTEGER PRIMARY KEY,kind TEXT NOT NULL,digest TEXT UNIQUE NOT NULL,previous_digest TEXT NOT NULL,chain_digest TEXT UNIQUE NOT NULL,raw TEXT NOT NULL)',
 "CREATE TRIGGER execution_inputs_no_update BEFORE UPDATE ON execution_inputs BEGIN SELECT RAISE(ABORT,'IMMUTABLE_EXECUTION_INPUT');END",
 "CREATE TRIGGER execution_inputs_no_delete BEFORE DELETE ON execution_inputs BEGIN SELECT RAISE(ABORT,'IMMUTABLE_EXECUTION_INPUT');END",
 "CREATE TRIGGER execution_identity_no_update BEFORE UPDATE ON execution_identity BEGIN SELECT RAISE(ABORT,'IMMUTABLE_EXECUTION_IDENTITY');END",
 "CREATE TRIGGER execution_identity_no_delete BEFORE DELETE ON execution_identity BEGIN SELECT RAISE(ABORT,'IMMUTABLE_EXECUTION_IDENTITY');END",
)


class CommitUncertain(RuntimeError):
    """Reopen the original attempt and reconcile before acknowledging it."""


def source_pins():
    here = Path(__file__).parent
    return {name: sha256((here / name).read_bytes()).hexdigest() for name in (
        '__init__.py', 'recovery_contracts.py', 'local_journal.py', 'recovery_host_adapter.py',
    )}


def initial_metadata():
    return {
        'schema_version': PROTOCOL, 'namespace': FIXTURE_NAMESPACE, 'revision': 0,
        'fence': 1, 'revoked': False, 'retired': False, 'writer_generation': 0,
        'writer_edition': None, 'writer_dependencies': None, 'writer_project': None,
        'writer_schema': WRITER_SCHEMA, 'writer_source': None, 'migration': None,
    }


def writer_handle(meta):
    return {
        'generation': meta['writer_generation'], 'edition_digest': meta['writer_edition'],
        'dependency_digest': meta['writer_dependencies'], 'project_digest': meta['writer_project'],
        'schema': meta['writer_schema'],
    }


def pack(value):
    if isinstance(value, (Command, ProducerReceipt)):
        return {'type': type(value).__name__, 'raw_hex': value.raw.hex()}
    if type(value) is bytes:
        return {'type': 'bytes', 'hex': value.hex()}
    if type(value) is dict:
        return {'type': 'mapping', 'items': [[k, pack(v)] for k, v in sorted(value.items())]}
    if type(value) in (tuple, list):
        return {'type': 'list', 'items': [pack(v) for v in value]}
    if value is None or type(value) in (str, int, float, bool):
        return {'type': 'scalar', 'value': value}
    raise LocalHold('UNSUPPORTED_INPUT')


def unpack(node):
    kind = node['type']
    if kind == 'mapping':
        return {k: unpack(v) for k, v in node['items']}
    if kind == 'list':
        return [unpack(v) for v in node['items']]
    if kind == 'bytes':
        return bytes.fromhex(node['hex'])
    if kind == 'scalar':
        return node['value']
    cls = {'Command': Command, 'ProducerReceipt': ProducerReceipt}[kind]
    return cls(bytes.fromhex(node['raw_hex']))


def projection(db):
    metadata = {k: json.loads(v) for k, v in db.execute('SELECT key,value FROM metadata')}
    operations = {}
    for op, family, attempt, raw, intent, auth, state, result, reason in db.execute(
        'SELECT operation,family,attempt,command,intent,auth_ref,state,result,reason FROM operations'
    ):
        operations[op] = {
            'family': family, 'attempt': attempt, 'command': raw, 'intent': intent, 'auth_ref': auth,
            'state': state, 'result': json.loads(result) if result is not None else None, 'reason': reason,
        }
    facts = [dict(zip(('digest', 'identity', 'operation', 'raw'), row)) for row in
             db.execute('SELECT digest,identity,operation,raw FROM facts ORDER BY digest')]
    return {'metadata': metadata, 'operations': operations, 'facts': facts}


def _replay_control(kind, meta, p, writer, operations):
    if integer(p['expected_revision'], 'expected_revision') != meta['revision']:
        raise LocalHold('CONTROL_REVISION')
    if kind == 'writer_accept':
        generation = integer(p['expected_generation'], 'expected_generation')
        for field in ('edition_digest', 'dependency_digest', 'project_digest'):
            hash_address(p[field])
        identifier(p['source_ref'], 'source_ref')
        if (generation != meta['writer_generation'] or p['observed_schema'] != WRITER_SCHEMA
                or meta['writer_project'] not in (None, p['project_digest'])
                or (generation == 0 and operations)):
            raise LocalHold('WRITER_GENERATION')
        meta.update(writer_generation=generation + 1, writer_edition=p['edition_digest'],
                    writer_dependencies=p['dependency_digest'], writer_project=p['project_digest'],
                    writer_source=p['source_ref'])
    else:
        if (canonical(writer) != canonical(writer_handle(meta)) or type(p['revoked']) is not bool
                or type(p['retired']) is not bool or integer(p['fence'], 'fence') < meta['fence']):
            raise LocalHold('CONTROL_HISTORY')
        meta.update(fence=p['fence'], revoked=p['revoked'], retired=p['retired'])
    meta['revision'] += 1


def _apply(state, history, event):
    meta, operations = state['metadata'], state['operations']
    if canonical(meta) != canonical(event['control_context']):
        raise LocalHold('CONTROL_CONTEXT')
    kind = event['kind']
    writer = event['writer_handle']
    p = unpack(event['parameters'])
    if pack(p) != event['parameters']:
        raise LocalHold('EXECUTION_INPUT_ENCODING')
    if kind in ('writer_accept', 'set_control'):
        _replay_control(kind, meta, p, writer, operations)
        return

    command = p['command']
    d = validate_command(command)
    target = Path(d['target'])
    if target.resolve() != target or not target.is_relative_to(Path(history.journal).parent):
        raise LocalHold('TARGET_SCOPE')
    op = d['operation_id']
    original = operations.get(op)
    if meta['writer_generation'] < 1 or canonical(writer) != canonical(writer_handle(meta)):
        raise LocalHold('WRITER_HISTORY')
    if kind == 'claim':
        # Only reconstruct a single historical claim. There is no claim entry point.
        check_control(meta, d, d['payload']['expected_revision'])
        identifier(p['auth_ref'], 'auth_ref')
        if operations or p['request'] is not None:
            raise LocalHold('UNSUPPORTED_CLAIM_HISTORY')
        operations[op] = {
            'family': d['payload']['family_id'], 'attempt': d['attempt_id'], 'command': command.raw.decode(),
            'intent': command.digest, 'auth_ref': p['auth_ref'], 'state': 'CLAIMED', 'result': None, 'reason': None,
        }
    elif original is None or original['command'] != command.raw.decode():
        raise LocalHold('ORIGINAL_ATTEMPT')
    elif kind == 'start':
        # This is an observed, historical start marker. Apply no effect.
        check_control(meta, d, meta['revision'])
        now = integer(p['now'], 'now')
        if (original['state'] != 'CLAIMED' or history.start is not None
                or now >= integer(p['expires_at'], 'expires_at')):
            raise LocalHold('INVALID_START_HISTORY')
        history.start = (op, 'STARTED', canonical({
            'attempt_id': d['attempt_id'], 'at': now, 'phase': 'actual local executor entered before computation',
        }).decode())
        return  # A start marker did not advance the original journal revision.
    elif kind == 'unknown':
        if original['state'] not in ('CLAIMED', 'UNKNOWN') or type(p['reason']) is not str:
            raise LocalHold('UNKNOWN_HISTORY')
        original.update(state='UNKNOWN', reason=p['reason'])
    elif kind == AUTHORITY_EVENT:
        revision = history.admit(p['revision_raw'], command, meta, original)
        if p['authenticated_issuer'] != revision['binding']['issuer']:
            raise LocalHold('ISSUER_HISTORY')
    elif kind == SETTLEMENT_EVENT:
        frame = p['host_authority']
        check_control(meta, d, p['expected_revision'])
        if history.settlement is not None or original['state'] != 'UNKNOWN':
            raise LocalHold('SETTLEMENT_HISTORY')
        binding = history.grant(command, meta, original, frame['checked_at'], frame['revision_digest'])
        if any(frame[k] != binding[k] for k in ('caller', 'producer', 'producer_instance', 'lease')):
            raise LocalHold('AUTHORITY_HISTORY')
        receipts, result = sealed_result(frame['sealed'], binding, command, original)
        if receipts != p['receipts'] or canonical(result) != canonical(p['result']):
            raise LocalHold('SETTLEMENT_RESULT_HISTORY')
        state['facts'] = sorted((
            {'digest': r.digest, 'identity': r.identity, 'operation': op, 'raw': r.raw.decode()}
            for r in receipts
        ), key=lambda row: row['digest'])
        original.update(state='COMPLETE', result=result)
        history.settlement = {**frame, 'binding': binding, 'result_revision': meta['revision'] + 1}
    else:
        raise LocalHold('UNSUPPORTED_HISTORY')
    meta['revision'] += 1


def chain_digest(sequence, previous, address):
    return digest({'sequence': sequence, 'previous': previous, 'input_digest': address})


def lifecycle_records(binding, result, frame, revision):
    at = frame['checked_at']
    return (
        ('LATE_RESULT_RECONCILED', {'capture': binding['sealed_digest'], 'at': at,
                                    'authority_revision_digest': frame['revision_digest'], 'qualification': 'TEST_ONLY'}),
        ('RESULT_RECORDED', {'proof_sha256': result['proof_sha256'], 'at': at, 'result_revision': revision}),
        ('RETURN_READY', {'proof_sha256': result['proof_sha256'], 'at': at, 'delivery': 'not yet observed by caller'}),
    )


def _load(db, path):
    if db.execute('PRAGMA application_id').fetchone() != (APPID,):
        raise LocalHold('FOREIGN_APPLICATION')
    sql = {s for (s,) in db.execute("SELECT sql FROM sqlite_master WHERE name NOT GLOB 'sqlite_*'")}
    if sql != set(SCHEMA_SQL):
        raise LocalHold('SCHEMA_DRIFT')
    pins = source_pins()
    meta = initial_metadata()
    identity = {'schema': 'private.execution-inputs.v1', 'initial_metadata': meta, 'pins': pins,
                'history': 'FULL_FROM_EMPTY', 'authority': 'NONE'}
    if db.execute('SELECT raw,digest FROM execution_identity WHERE singleton=1').fetchone() != (
        canonical(identity).decode(), digest(identity)
    ):
        raise LocalHold('INDETERMINATE_IDENTITY')
    state = {'metadata': meta, 'operations': {}, 'facts': []}
    history = RecoveryHistory(str(path))
    previous = ZERO
    count = 0
    for seq, kind, address, prior, chain, raw in db.execute('SELECT * FROM execution_inputs ORDER BY sequence'):
        event = decode(raw.encode())
        if (seq != count + 1 or prior != previous or canonical(event).decode() != raw or digest(event) != address
                or chain != chain_digest(seq, prior, address) or event['kind'] != kind or event['source_pins'] != pins):
            raise LocalHold('INDETERMINATE_CHAIN')
        _apply(state, history, event)
        if digest(state) != event['after_projection_digest']:
            raise LocalHold('INDETERMINATE_TRANSITION')
        previous, count = chain, seq
    if (db.execute('SELECT sequence,chain_digest FROM execution_head WHERE singleton=1').fetchone() != (count, previous)
            or canonical(state) != canonical(projection(db))):
        raise LocalHold('INDETERMINATE_PROJECTION')

    expected = [history.start] if history.start is not None else []
    if history.settlement:
        frame = history.settlement
        op = frame['binding']['operation_id']
        result = state['operations'][op]['result']
        expected.extend((op, kind, canonical(data).decode()) for kind, data in
                        lifecycle_records(frame['binding'], result, frame, frame['result_revision']))
    observed = db.execute("SELECT operation,kind,raw FROM lifecycle WHERE kind IN "
                          "('STARTED','LATE_RESULT_RECONCILED','RESULT_RECORDED','RETURN_READY') ORDER BY sequence").fetchall()
    if observed != expected:
        raise LocalHold('INDETERMINATE_LIFECYCLE')
    return state, history


def _commit(db):
    # A failure here cannot tell the caller which side of the durable boundary it saw.
    db.execute('COMMIT')


class LocalJournal:
    """An existing, single-link journal in a caller-designated private fixture directory.

    The custodian retains (device, inode) across restarts. Only clean rollback-mode
    SQLite files qualify. Opening never initializes a missing database or recovers a hot sidecar.
    """

    def __init__(self, path, namespace, *, fixture_root, file_identity, writer=None):
        self.path = Path(path)
        self.namespace = namespace
        self.fixture_root = Path(fixture_root)
        self.file_identity = file_identity
        self.writer = writer

    def _check_path(self):
        path = self.path
        if (self.namespace != FIXTURE_NAMESPACE or self.fixture_root != self.fixture_root.resolve(strict=True)
                or path.parent != self.fixture_root or path != path.resolve(strict=True)):
            raise LocalHold('JOURNAL_SCOPE')
        directory = self.fixture_root.stat()
        info = path.lstat()
        if (directory.st_mode & 0o077 or directory.st_uid != os.geteuid()
                or not stat.S_ISREG(info.st_mode) or info.st_nlink != 1 or info.st_uid != os.geteuid()
                or (info.st_dev, info.st_ino) != self.file_identity):
            raise LocalHold('JOURNAL_CUSTODY')
        # SQLite may create WAL sidecars or recover a hot rollback journal on
        # its first read. Inspect before any SQLite open, under exclusive fixture custody.
        if any(os.path.lexists(str(path) + suffix) for suffix in ('-journal', '-wal', '-shm')):
            raise LocalHold('UNRESOLVED_SIDECAR')
        with path.open('rb') as f:
            header = f.read(100)
        if (len(header) != 100 or header[:16] != b'SQLite format 3\x00' or header[18:20] != b'\x01\x01'
                or int.from_bytes(header[68:72], 'big') != APPID):
            raise LocalHold('UNSUPPORTED_JOURNAL_HEADER')

    @contextmanager
    def _transaction(self, *, immediate):
        self._check_path()
        mode = 'rw' if immediate else 'ro'
        db = sqlite3.connect(f'{self.path.as_uri()}?mode={mode}', uri=True, isolation_level=None, timeout=3)
        committed = False
        try:
            db.execute('PRAGMA trusted_schema=OFF')
            db.execute('BEGIN IMMEDIATE' if immediate else 'BEGIN')
            state, history = _load(db, self.path)
            yield db, state, history
            if db.total_changes:
                try:
                    _commit(db)
                except Exception as exc:
                    raise CommitUncertain('RECONCILE_ORIGINAL_ATTEMPT') from exc
                committed = True
            # A read, duplicate or refusal needs no commit.
        except BaseException:
            try:
                db.close()  # rolls back any still-open transaction
            except Exception:
                pass  # never replace the original failure, including CommitUncertain
            raise
        else:
            try:
                db.close()
            except Exception as exc:
                if committed:
                    raise CommitUncertain('RECONCILE_ORIGINAL_ATTEMPT') from exc
                raise

    def _check_writer(self, meta):
        if (meta['writer_generation'] < 1 or meta['migration'] is not None
                or canonical(self.writer) != canonical(writer_handle(meta))):
            raise LocalHold('STALE_WRITER_GENERATION')

    def _record(self, db, meta, kind, parameters):
        """Append the complete typed recovery input beside the materialized changes."""
        if kind not in (AUTHORITY_EVENT, SETTLEMENT_EVENT) or not db.in_transaction:
            raise LocalHold('RECOVERY_TRANSACTION_REQUIRED')
        db.execute("UPDATE metadata SET value=? WHERE key='revision'", (str(meta['revision'] + 1),))
        seq, previous = db.execute('SELECT sequence,chain_digest FROM execution_head WHERE singleton=1').fetchone()
        event = {'source_pins': source_pins(), 'kind': kind, 'parameters': pack(parameters),
                 'control_context': meta, 'writer_handle': self.writer, 'after_projection_digest': digest(projection(db))}
        raw = canonical(event)
        if len(raw) > 4 * 1024 * 1024:
            raise LocalHold('HISTORY_FRAME_TOO_LARGE')
        address = sha256(raw).hexdigest()
        chain = chain_digest(seq + 1, previous, address)
        db.execute('INSERT INTO execution_inputs VALUES(?,?,?,?,?,?)',
                   (seq + 1, kind, address, previous, chain, raw.decode()))
        db.execute('UPDATE execution_head SET sequence=?,chain_digest=? WHERE singleton=1', (seq + 1, chain))
