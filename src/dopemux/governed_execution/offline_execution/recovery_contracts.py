"""Wire contracts for the private_local.v1 recovery subset."""

from __future__ import annotations

import json
import re
from dataclasses import dataclass
from hashlib import sha256
from typing import Any, Protocol


FIXTURE_NAMESPACE = 'TEST_ONLY:gov.recovery.first-deployment.20261120.r1'
PROTOCOL = 'private_local.v1'
_LIMIT = 1048576


class LocalHold(ValueError):
    """The fixture could not prove the requested operation."""


class ContractError(ValueError):
    """Malformed local object, before any cross-record decision."""


def integer(value: Any, name: str, minimum: int = 0) -> int:
    if type(value) is not int or value < minimum:
        raise ContractError(f'{name}: expected integer >= {minimum}')
    return value


def identifier(value: Any, name: str) -> str:
    if not isinstance(value, str) or not value or len(value) > 4096:
        raise ContractError(f'{name}: missing/invalid identity')
    return value


def hash_address(value: Any) -> str:
    if not isinstance(value, str) or re.fullmatch('[0-9a-f]{64}', value) is None:
        raise ContractError('expected lowercase SHA-256 address')
    return value


def canonical(value: Any) -> bytes:
    try:
        return json.dumps(value, sort_keys=True, separators=(',', ':'),
                          ensure_ascii=False, allow_nan=False).encode('utf-8')
    except (TypeError, ValueError) as exc:
        raise ContractError(str(exc)) from exc


def digest(value: Any) -> str:
    return sha256(canonical(value)).hexdigest()


def _pairs(pairs):
    result = {}
    for key, value in pairs:
        if key in result:
            raise ContractError(f'duplicate JSON key: {key}')
        result[key] = value
    return result


def _constant(value):
    raise ContractError(f'nonfinite JSON number: {value}')


def decode(raw: bytes) -> dict:
    if type(raw) is not bytes or len(raw) > 4 * 1024 * 1024:
        raise ContractError('expected bounded immutable JSON bytes')
    try:
        value = json.loads(raw.decode('utf-8'), object_pairs_hook=_pairs, parse_constant=_constant)
    except (UnicodeError, ValueError, RecursionError) as exc:
        raise ContractError(str(exc)) from exc
    if not isinstance(value, dict):
        raise ContractError('expected JSON object')
    return value


@dataclass(frozen=True)
class ProducerReceipt:
    raw: bytes

    def __post_init__(self):
        d = decode(self.raw)
        fields = {'schema_version', 'receipt_id', 'producer', 'producer_instance', 'auth_ref', 'kind',
                  'workstream_id', 'stage_id', 'operation_id', 'submission_id', 'attempt_id', 'allocation_id',
                  'owner_epoch', 'occurred_at', 'observed_at', 'clock_domain', 'evidence_refs', 'payload'}
        if set(d) != fields or d['schema_version'] != 'operation_protocol.v1' or d['kind'] not in {'effect_committed', 'result'}:
            raise ContractError('invalid receipt fields/version/kind')
        for key in fields - {'payload', 'owner_epoch', 'occurred_at', 'observed_at', 'evidence_refs', 'clock_domain'}:
            identifier(d[key], key)
        for key in ('owner_epoch', 'occurred_at', 'observed_at'):
            integer(d[key], key)
        if d['clock_domain'] is not None:
            identifier(d['clock_domain'], 'clock_domain')
        if not isinstance(d['evidence_refs'], list) or not d['evidence_refs']:
            raise ContractError('evidence references required')
        for value in d['evidence_refs']:
            identifier(value, 'evidence_ref')
        if type(d['payload']) is not dict:
            raise ContractError('receipt payload')
        if d['kind'] == 'effect_committed':
            integer(d['payload'].get('effect_ordinal'), 'effect_ordinal', 1)
            identifier(d['payload'].get('effect_id'), 'effect_id')

    @property
    def data(self) -> dict:
        return decode(self.raw)

    @property
    def digest(self) -> str:
        return sha256(self.raw).hexdigest()

    @property
    def identity(self) -> str:
        d = self.data
        return canonical([d['producer'], d['producer_instance'], d['receipt_id']]).decode()


@dataclass(frozen=True)
class Command:
    raw: bytes

    def __post_init__(self):
        d = decode(self.raw)
        fields = {'kind', 'command_id', 'workstream_id', 'stage_id', 'operation_id', 'submission_id',
                  'attempt_id', 'allocation_id', 'domain', 'ordinal', 'target', 'owner_epoch', 'fence',
                  'scope_digest', 'payload'}
        if set(d) != fields or d['kind'] != 'commit':
            raise ContractError('unsupported command contract')
        for key in fields - {'ordinal', 'owner_epoch', 'fence', 'payload'}:
            identifier(d[key], key)
        hash_address(d['scope_digest'])
        for key in ('ordinal', 'owner_epoch', 'fence'):
            integer(d[key], key, 1 if key == 'ordinal' else 0)
        if not isinstance(d['payload'], dict):
            raise ContractError('command payload must be object')

    @classmethod
    def create(cls, **fields) -> Command:
        return cls(canonical(fields))

    @property
    def data(self) -> dict:
        return decode(self.raw)

    @property
    def digest(self) -> str:
        return sha256(self.raw).hexdigest()


AUTHORITY_EVENT = 'host_recovery_authority'
SETTLEMENT_EVENT = 'host_late_complete'
SCHEMA = 'private.host-recovery-authority.fixture.v1'
EFFECT = 'recover_existing_sealed_result'
BINDING_FIELDS = {
    'namespace', 'journal', 'effect', 'action', 'command_digest', 'operation_id',
    'family_id', 'attempt_id', 'owner_epoch', 'issuer', 'caller', 'producer',
    'producer_instance', 'sealed_digest', 'writer_generation', 'fence',
    'lease', 'lease_expires_at',
}
REVISION_FIELDS = {'schema', 'binding', 'binding_digest', 'revision', 'predecessor',
                   'decision', 'not_before', 'expires_at'}


@dataclass(frozen=True)
class OriginalResult:
    producer: str
    producer_instance: str
    sealed: bytes


@dataclass(frozen=True)
class AuthorityView:
    """Returned only when the trusted source has a complete, resolved view."""
    revision_digest: str
    lease: str


class FixtureBoundary(Protocol):
    """Injected trusted readers. No transaction handle or write port is exposed."""

    def authenticate_decision(self, evidence: object, raw: bytes) -> str | None: ...
    def authenticate_submitter(self, evidence: object, request: bytes) -> str | None: ...
    def current_authority(self, binding_digest: str) -> AuthorityView | None: ...
    def lookup_original(self, command: Command) -> OriginalResult | None: ...
    def now(self) -> int: ...


@dataclass
class RecoveryHistory:
    journal: str
    head: dict | None = None
    settlement: dict | None = None
    start: tuple | None = None

    def admit(self, raw, command, meta, original):
        if type(raw) is not bytes or len(raw) > 8192:
            raise LocalHold('RECOVERY_REVISION_BYTES')
        revision = decode(raw)
        if set(revision) != REVISION_FIELDS or revision['schema'] != SCHEMA or canonical(revision) != raw:
            raise LocalHold('RECOVERY_REVISION_SHAPE')
        binding = revision['binding']
        if type(binding) is not dict or set(binding) != BINDING_FIELDS or revision['binding_digest'] != digest(binding):
            raise LocalHold('RECOVERY_BINDING_DIGEST_OR_SHAPE')
        bound_original(binding, command, meta, self.journal, original)
        for name in ('issuer', 'caller', 'producer', 'producer_instance', 'lease'):
            value = binding[name]
            if type(value) is not str or not value.startswith('SYNTHETIC:') or not 10 < len(value) <= 512:
                raise LocalHold('RECOVERY_SYNTHETIC_PRINCIPAL_OR_LEASE')
        hash_address(binding['sealed_digest'])
        for name in ('owner_epoch', 'writer_generation', 'fence', 'lease_expires_at'):
            integer(binding[name], name, 1)
        for name in ('revision', 'not_before', 'expires_at'):
            integer(revision[name], name)
        if not revision['not_before'] < revision['expires_at'] <= binding['lease_expires_at']:
            raise LocalHold('RECOVERY_INVALID_VALIDITY_OR_LEASE')
        if revision['decision'] not in ('issue', 'revoke'):
            raise LocalHold('RECOVERY_UNKNOWN_REVISION_DECISION')
        previous = self.head
        if previous is None:
            if (revision['revision'], revision['predecessor'], revision['decision']) != (1, None, 'issue'):
                raise LocalHold('RECOVERY_FIRST_REVISION_REQUIRED')
        elif (binding != previous['binding'] or revision['revision'] != previous['revision'] + 1
              or revision['predecessor'] != digest(previous)
              or revision['decision'] == previous['decision'] == 'revoke'):
            raise LocalHold('RECOVERY_REVISION_PREDECESSOR_OR_SCOPE')
        self.head = revision
        return revision

    def grant(self, command, meta, original, checked_at, revision_digest):
        head = self.head
        if head is None or head['decision'] != 'issue' or digest(head) != revision_digest:
            raise LocalHold('RECOVERY_NO_CURRENT_ISSUE')
        binding = head['binding']
        bound_original(binding, command, meta, self.journal, original)
        integer(checked_at, 'checked_at')
        if not head['not_before'] <= checked_at < min(head['expires_at'], binding['lease_expires_at']):
            raise LocalHold('RECOVERY_GRANT_OR_LEASE_OUTSIDE_VALIDITY')
        return binding


def bound_original(binding, command, meta, journal, original):
    d = validate_command(command)
    check_control(meta, d, meta['revision'])
    expected = {
        'namespace': FIXTURE_NAMESPACE, 'journal': journal, 'effect': EFFECT,
        'action': d['payload']['action'], 'command_digest': command.digest,
        'operation_id': d['operation_id'], 'family_id': d['payload']['family_id'],
        'attempt_id': d['attempt_id'], 'owner_epoch': d['owner_epoch'],
        'writer_generation': meta.get('writer_generation', 0), 'fence': meta['fence'],
    }
    if meta['namespace'] != FIXTURE_NAMESPACE or any(binding[name] != value for name, value in expected.items()):
        raise LocalHold('RECOVERY_ORIGINAL_SCOPE_OR_OWNERSHIP')
    if (original is None or original['intent'] != command.digest or original['command'] != command.raw.decode()
            or original['family'] != binding['family_id'] or original['attempt'] != binding['attempt_id']):
        raise LocalHold('RECOVERY_ORIGINAL_OPERATION_MISSING_OR_CONFLICTING')


def sealed_result(raw, binding, command, original):
    if type(raw) is not bytes or not 0 < len(raw) <= _LIMIT or sha256(raw).hexdigest() != binding['sealed_digest']:
        raise LocalHold('RECOVERY_SEALED_RESULT_IDENTITY')
    value = decode(raw)
    if (set(value) != {'schema', 'namespace', 'command', 'writer_generation', 'receipts', 'result'}
            or type(value['receipts']) is not list or len(value['receipts']) != 2):
        raise LocalHold('RECOVERY_SEALED_RESULT_SHAPE')
    receipts = [ProducerReceipt(canonical(item)) for item in value['receipts']]
    result = value['result']
    if capture_bytes(binding['namespace'], command, receipts, result, binding['writer_generation']) != raw:
        raise LocalHold('RECOVERY_SEALED_RESULT_SCOPE_OR_CANONICAL_BYTES')
    validate_facts(command, receipts, result, original['auth_ref'])
    hash_address(result.get('proof_sha256'))
    if any((item.data['producer'], item.data['producer_instance']) !=
           (binding['producer'], binding['producer_instance']) for item in receipts):
        raise LocalHold('RECOVERY_ORIGINAL_PRODUCER_MISMATCH')
    return receipts, result


def validate_command(command):
    if type(command) is not Command:
        raise LocalHold('ACTUAL_COMMAND_REQUIRED')
    d = command.data
    p = d['payload']
    hashes = {'source_digest', 'input_digest', 'output_digest', 'runtime_digest'}
    counts = {'max_attempts': 1, 'retries': 0, 'provider_calls': 0}
    fields = {'protocol', 'action', 'family_id', 'expected_revision'} | hashes | counts.keys()
    if (d['domain'] != PROTOCOL or d['ordinal'] != 1 or set(p) != fields
            or p['protocol'] != PROTOCOL or p['action'] not in {'release_index', 'project_report', 'project_tests'}):
        raise LocalHold('CLOSED_PRIVATE_LOCAL_COMMAND')
    identifier(p['family_id'], 'family_id')
    integer(p['expected_revision'], 'expected_revision')
    for key in hashes:
        hash_address(p[key])
    for key, expected in counts.items():
        if integer(p[key], key) != expected:
            raise LocalHold('ONE_PRIVATE_EFFECT_NO_PROVIDER_RETRY')
    return d


def check_control(meta, command_data, expected_revision):
    if (integer(meta['revision'], 'revision') != integer(expected_revision, 'expected_revision')
            or integer(meta['fence'], 'fence') != command_data['fence']
            or meta['revoked'] is not False or meta['retired'] is not False
            or meta['migration'] is not None):
        raise LocalHold('STALE_OR_REVOKED_CONTROL')


def capture_bytes(namespace, command, receipts, result, writer_generation):
    integer(writer_generation, 'writer_generation', 1)
    return canonical({
        'schema': 'private.controller-capture.v1', 'namespace': namespace,
        'command': command.digest, 'writer_generation': writer_generation,
        'receipts': [r.data for r in receipts], 'result': result,
    })


def validate_facts(command, receipts, result, auth_ref):
    d = command.data
    lineage = ('workstream_id', 'stage_id', 'operation_id', 'submission_id',
               'attempt_id', 'allocation_id', 'owner_epoch')
    if (type(result) is not dict or len(receipts) != 2
            or {r.data['kind'] for r in receipts} != {'effect_committed', 'result'}
            or len({r.identity for r in receipts}) != 2):
        raise LocalHold('EXACT_EFFECT_AND_RESULT_REQUIRED')
    for receipt in receipts:
        x = receipt.data
        p = x['payload']
        if (any(x[key] != d[key] for key in lineage)
                or x['auth_ref'] != auth_ref or p.get('protocol') != PROTOCOL
                or p.get('command_digest') != command.digest or p.get('result_digest') != digest(result)):
            raise LocalHold('RECEIPT_LINEAGE_OR_RESULT_CONFLICT')
        if x['kind'] == 'effect_committed' and (p['effect_ordinal'], p['effect_id']) != (1, d['operation_id'] + ':effect'):
            raise LocalHold('EFFECT_IDENTITY_CONFLICT')
