"""Recover one original sealed result against an existing fixture journal."""

from functools import wraps
from hashlib import sha256

from .local_journal import CommitUncertain, LocalJournal, lifecycle_records
from .recovery_contracts import (
    AUTHORITY_EVENT, SETTLEMENT_EVENT, FIXTURE_NAMESPACE, AuthorityView, Command,
    FixtureBoundary, LocalHold, OriginalResult, bound_original, canonical, digest,
    hash_address, sealed_result, validate_command,
)


def _public(method):
    """Expose one denial across absent, conflicting and inaccessible receipts."""
    @wraps(method)
    def guarded(*args, **kwargs):
        try:
            return method(*args, **kwargs)
        except CommitUncertain:
            raise
        except Exception:
            pass
        raise LocalHold('RECOVERY_REFUSED')
    return guarded


class RecoveryHostAdapter:
    def __init__(self, journal: LocalJournal, boundary: FixtureBoundary):
        self.journal = journal
        self.boundary = boundary

    @_public
    def admit(self, command: Command, raw: bytes, *, evidence: object) -> str:
        """Serialize an authenticated issue or revoke in the settlement journal."""
        with self.journal._transaction(immediate=True) as (db, state, history):
            meta = state['metadata']
            self.journal._check_writer(meta)
            issuer = self.boundary.authenticate_decision(evidence, raw)
            original = state['operations'].get(validate_command(command)['operation_id'])
            duplicate = history.head is not None and raw == canonical(history.head)
            if duplicate:
                revision = history.head
                bound_original(revision['binding'], command, meta, history.journal, original)
            else:
                revision = history.admit(raw, command, meta, original)
            if type(raw) is not bytes or type(issuer) is not str or issuer != revision['binding']['issuer']:
                raise LocalHold()
            if not duplicate:
                self.journal._record(db, meta, AUTHORITY_EVENT, {
                    'command': command, 'revision_raw': raw, 'authenticated_issuer': issuer,
                })
            return digest(revision)

    def _authenticate(self, purpose, binding, command, address, revision_digest, evidence):
        request = canonical({
            'schema': 'private.host-recovery-request.fixture.v1', 'purpose': purpose,
            'binding_digest': digest(binding), 'journal': str(self.journal.path),
            'namespace': FIXTURE_NAMESPACE, 'command_digest': command.digest,
            'sealed_digest': address, 'revision_digest': revision_digest,
        })
        caller = self.boundary.authenticate_submitter(evidence, request)
        if (type(caller) is not str or caller != binding['caller']
                or command.digest != binding['command_digest'] or address != binding['sealed_digest']):
            raise LocalHold()
        return caller

    @_public
    def lookup(self, command: Command, sealed_digest: str, *, evidence: object) -> bytes:
        """Read committed bytes using independent, exact lookup authorization."""
        validate_command(command)
        hash_address(sealed_digest)
        with self.journal._transaction(immediate=False) as (_, _, history):
            binding = history.head['binding']
            self._authenticate('lookup', binding, command, sealed_digest, None, evidence)
            if history.settlement is None:
                raise LocalHold()
            return history.settlement['sealed']

    def submit(self, command, raw, *, revision_digest, evidence, read_evidence):
        """Submit an original seal. A repeated request uses the same reconciliation rules."""
        return self.reconcile(command, raw, revision_digest=revision_digest,
                              evidence=evidence, read_evidence=read_evidence)

    @_public
    def reconcile(self, command, raw, *, revision_digest, evidence, read_evidence):
        """Inspect and, only if proven absent and authorized, settle under one fresh write lock."""
        validate_command(command)
        issue = revision_digest
        hash_address(issue)
        if type(raw) is not bytes or not 0 < len(raw) <= 1048576:
            raise LocalHold()
        address = sha256(raw).hexdigest()
        with self.journal._transaction(immediate=True) as (db, state, history):
            binding = history.head['binding']
            self._authenticate('lookup', binding, command, address, None, read_evidence)
            settled = history.settlement
            if settled is not None:
                if settled['sealed'] != raw or settled['revision_digest'] != issue:
                    raise LocalHold()
                return settled['sealed']

            meta = state['metadata']
            self.journal._check_writer(meta)
            original = state['operations'][validate_command(command)['operation_id']]
            if original['state'] != 'UNKNOWN':
                raise LocalHold()
            caller = self._authenticate('settle', binding, command, address, issue, evidence)
            receipts, result = sealed_result(raw, binding, command, original)
            authoritative = self.boundary.lookup_original(command)
            if (type(authoritative) is not OriginalResult or type(authoritative.sealed) is not bytes
                    or authoritative != OriginalResult(binding['producer'], binding['producer_instance'], raw)):
                raise LocalHold()
            view = self.boundary.current_authority(digest(binding))
            if type(view) is not AuthorityView or view != AuthorityView(issue, binding['lease']):
                raise LocalHold()
            now = self.boundary.now()
            history.grant(command, meta, original, now, issue)

            op = binding['operation_id']
            updated = db.execute("UPDATE operations SET state='COMPLETE',result=? WHERE operation=? "
                                 "AND attempt=? AND intent=? AND state='UNKNOWN'",
                                 (canonical(result).decode(), op, binding['attempt_id'], command.digest))
            if updated.rowcount != 1:
                raise LocalHold()
            for r in receipts:
                db.execute('INSERT INTO facts VALUES(?,?,?,?)', (r.digest, r.identity, op, r.raw.decode()))
            frame = {'revision_digest': issue, 'checked_at': now, 'sealed': raw, 'caller': caller,
                     'lease': view.lease, 'producer': authoritative.producer,
                     'producer_instance': authoritative.producer_instance}
            for kind, data in lifecycle_records(binding, result, frame, meta['revision'] + 1):
                db.execute('INSERT INTO lifecycle(operation,kind,raw) VALUES(?,?,?)',
                           (op, kind, canonical(data).decode()))
            self.journal._record(db, meta, SETTLEMENT_EVENT, {
                'command': command, 'receipts': receipts, 'result': result,
                'expected_revision': meta['revision'], 'host_authority': frame,
            })
            return raw
