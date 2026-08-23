import json
import os
import time
import uuid
from dataclasses import asdict, dataclass, field
from datetime import datetime, timezone
from pathlib import Path


def _now_iso() -> str:
    return datetime.now(timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ")


def _parse_iso(ts: str) -> datetime:
    return datetime.strptime(ts, "%Y-%m-%dT%H:%M:%SZ").replace(tzinfo=timezone.utc)


@dataclass
class Claim:
    session_id: str
    worktree: str
    branch: str
    task: str
    pid: int
    files: list = field(default_factory=list)
    created_at: str = field(default_factory=_now_iso)
    last_heartbeat: str = field(default_factory=_now_iso)

    def to_json(self) -> str:
        return json.dumps(asdict(self), indent=2)

    @staticmethod
    def from_json(text: str) -> "Claim":
        return Claim(**json.loads(text))

    def is_stale(self, stale_min: int):
        age = datetime.now(timezone.utc) - _parse_iso(self.last_heartbeat)
        return age.total_seconds() > stale_min * 60


class ClaimConflict(Exception):
    """Claim already exists."""


class ClaimManager:
    def __init__(self, claims_dir: str = "./data/state/claims", timeout_min: int = 10):
        self.claims_dir = Path(claims_dir)
        self.claims_dir.mkdir(parents=True, exist_ok=True)
        self.timeout_min = timeout_min

    def _path(self, worktree: str) -> Path:
        return self.claims_dir / f"{worktree}.json"

    def create_claim(
        self,
        worktree: str,
        branch: str,
        task: str,
        pid: int,
        files: list | None = None,
        session_id: str | None = None,
    ) -> Claim:
        claim = Claim(
            session_id=session_id or f"agent-{uuid.uuid4().hex[:16]}",
            worktree=worktree,
            branch=branch,
            task=task,
            pid=pid,
            files=files or [],
        )
        path = self._path(worktree)
        try:
            fd = os.open(path, os.O_CREAT | os.O_EXCL, 0o644)
            with os.fdopen(fd, "w") as f:
                f.write(claim.to_json())
            return claim
        except FileExistsError:
            existing = None
            for _ in range(20):
                existing = self.read_claim(worktree)
                if existing is not None:
                    break
                time.sleep(0.1)
            if existing is None:
                raise ClaimConflict(f"'{worktree}' is claimed by another agent")
            raise ClaimConflict(
                f"'{worktree}' is already claimed by {existing.session_id} "
                f"(task: {existing.task!r}, last heartbeat: {existing.last_heartbeat})"
            )

    def read_claim(self, worktree: str) -> Claim | None:
        path = self._path(worktree)
        if not path.exists():
            return None
        try:
            return Claim.from_json(path.read_text())
        except (json.JSONDecodeError, TypeError):
            return None

    def heartbeat(self, worktree: str) -> bool:
        try:
            claim = self.read_claim(worktree)
        except (json.JSONDecodeError, TypeError):
            return False
        if claim is None:
            return False
        claim.last_heartbeat = _now_iso()
        self._path(worktree).write_text(claim.to_json())
        return True

    def release(self, worktree: str):
        path = self._path(worktree)
        path.unlink(missing_ok=True)

    def list_claims(self) -> list:
        claims = []
        for path in self.claims_dir.glob("*.json"):
            try:
                claims.append(Claim.from_json(path.read_text()))
            except (json.JSONDecodeError, TypeError):
                continue
        return claims

    def check_claim_for_files(self, files: list, exclude_worktree: str) -> dict:
        conflicts = {}
        for claim in self.list_claims():
            if claim.worktree == exclude_worktree:
                continue
            if claim.is_stale(self.timeout_min):
                continue
            for f in claim.files:
                if f in files:
                    conflicts[f] = claim
        return conflicts

    def reap_dead(self) -> list:
        reaped = []
        for claim in self.list_claims():
            if claim.is_stale(self.timeout_min):
                self.release(claim.worktree)
                reaped.append(claim.worktree)
        return reaped
