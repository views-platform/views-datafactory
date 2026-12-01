#!/usr/bin/env python3
"""Server hardening verification — run on the Hetzner server.

Checks that the views-deploy service account is correctly configured:
user exists, owns the pipeline, has no sudo, cron is migrated, and
data symlinks resolve through the service account's home.

Usage (on server):
    python3 scripts/verify_server_hardening.py

Exits 0 if all checks pass, 1 otherwise.
Does NOT modify any files or configuration.
"""

from __future__ import annotations

import grp
import os
import pwd
import subprocess
import sys
from pathlib import Path

SERVICE_USER = "views-deploy"
SERVICE_HOME = Path(f"/home/{SERVICE_USER}")
REPO_DIR = SERVICE_HOME / "views-datafactory"
DATA_DIR = REPO_DIR / "data"
DEPLOY_TAG = SERVICE_HOME / ".views-deploy-tag"
PROFILE = SERVICE_HOME / ".profile"
SYMLINK_DIR = Path("/srv/views-data")

# Pipeline outputs served through a symlink in SYMLINK_DIR, because the
# pipeline also reads them back from under data/ (the ADR-041 skip gate reads
# the zarr store), so they cannot simply be written to the served path.
SERVED_LINKS = ("grid.zarr",)

# Served directories the producing script writes into directly, needing no
# link. Nygard's argument in Release It! §17.4 is that a symlink is the
# workaround for an output path that was not made configurable; where the
# path *is* configurable, there is nothing to work around. These must exist
# and be owned by the service account, since the pipeline writes them.
SERVED_DIRS = ("reference",)

# Files once served and since withdrawn. Nothing regenerates them, so a link
# left behind keeps serving a stale copy; each must be absent from SYMLINK_DIR.
# dataframe.parquet carried months on the wrong scale and had no reader (#680).
WITHDRAWN = ("dataframe.parquet",)

passed = 0
failed = 0


def still_served(served_dir: Path, names: tuple[str, ...]) -> list[str]:
    """Return the names that are still present in ``served_dir``.

    A dangling link counts as present: Caddy answers 404 for it today, but
    rolling back to a release that still wrote the file would fill it again
    and serve it.
    """
    return [
        name for name in names
        if (served_dir / name).exists() or (served_dir / name).is_symlink()
    ]


def check_withdrawn(served_dir: Path = SYMLINK_DIR) -> None:
    """Fail one check per withdrawn file still present in ``served_dir``."""
    left_behind = still_served(served_dir, WITHDRAWN)
    for name in WITHDRAWN:
        present = name in left_behind
        check(
            f"{name} no longer served",
            not present,
            f"remove {served_dir / name}" if present else "",
        )


def check(name: str, condition: bool, detail: str = "") -> None:
    """Record a check result."""
    global passed, failed  # noqa: PLW0603
    status = "PASS" if condition else "FAIL"
    suffix = f" — {detail}" if detail else ""
    print(f"  [{status}] {name}{suffix}")
    if condition:
        passed += 1
    else:
        failed += 1


def main() -> int:
    """Run all hardening checks."""
    print("=" * 60)
    print("SERVER HARDENING VERIFICATION")
    print(f"Service user: {SERVICE_USER}")
    print(f"Service home: {SERVICE_HOME}")
    print("=" * 60)
    print()

    # ── 1. User exists ──
    print("1. Service account")
    try:
        pw = pwd.getpwnam(SERVICE_USER)
        check("User exists", True, f"uid={pw.pw_uid}")
        check(
            "Home directory correct",
            pw.pw_dir == str(SERVICE_HOME),
            pw.pw_dir,
        )
        check("Shell is /bin/bash", pw.pw_shell == "/bin/bash")
    except KeyError:
        check("User exists", False, f"{SERVICE_USER} not found")
        print("\n  Cannot proceed — user does not exist.")
        return 1
    print()

    # ── 2. No sudo ──
    print("2. Privilege restriction")
    try:
        sudo_group = grp.getgrnam("sudo")
        in_sudo = SERVICE_USER in sudo_group.gr_mem
        check(
            "Not in sudo group",
            not in_sudo,
            "in sudo group!" if in_sudo else "correct",
        )
    except KeyError:
        check("Not in sudo group", True, "sudo group doesn't exist")

    try:
        admin_group = grp.getgrnam("admin")
        in_admin = SERVICE_USER in admin_group.gr_mem
        check(
            "Not in admin group",
            not in_admin,
            "in admin group!" if in_admin else "correct",
        )
    except KeyError:
        check("Not in admin group", True, "admin group doesn't exist")
    print()

    # ── 3. Repository and data ──
    print("3. Repository and data ownership")
    check("Repo directory exists", REPO_DIR.is_dir(), str(REPO_DIR))
    check("Data directory exists", DATA_DIR.is_dir(), str(DATA_DIR))

    if REPO_DIR.exists():
        repo_stat = REPO_DIR.stat()
        repo_owner = pwd.getpwuid(repo_stat.st_uid).pw_name
        check(
            "Repo owned by service user",
            repo_owner == SERVICE_USER,
            f"owner={repo_owner}",
        )

    if DATA_DIR.exists():
        data_stat = DATA_DIR.stat()
        data_owner = pwd.getpwuid(data_stat.st_uid).pw_name
        check(
            "Data owned by service user",
            data_owner == SERVICE_USER,
            f"owner={data_owner}",
        )
    print()

    # ── 4. Deploy tag ──
    print("4. Deployment gate")
    check("Deploy tag file exists", DEPLOY_TAG.is_file())
    if DEPLOY_TAG.is_file():
        tag_owner = pwd.getpwuid(DEPLOY_TAG.stat().st_uid).pw_name
        check(
            "Deploy tag owned by service user",
            tag_owner == SERVICE_USER,
            f"owner={tag_owner}",
        )
        tag_content = DEPLOY_TAG.read_text().strip()
        check(
            "Deploy tag is non-empty",
            len(tag_content) > 0,
            f"tag={tag_content}" if tag_content else "empty!",
        )
    print()

    # ── 5. Environment ──
    print("5. Environment")
    check("Profile exists", PROFILE.is_file())
    if PROFILE.is_file():
        profile_text = PROFILE.read_text()
        check(
            "UCDP_API_TOKEN in profile",
            "UCDP_API_TOKEN" in profile_text,
        )
    print()

    # ── 6. Cron ──
    print("6. Cron migration")
    try:
        result = subprocess.run(
            ["crontab", "-u", SERVICE_USER, "-l"],
            capture_output=True,
            text=True,
            timeout=5,
        )
        user_cron = result.stdout
        check(
            "Service user has cron entry",
            "refresh_pipeline" in user_cron,
            "refresh_pipeline.sh found"
            if "refresh_pipeline" in user_cron
            else "not found!",
        )
    except (subprocess.TimeoutExpired, FileNotFoundError):
        check("Service user has cron entry", False, "crontab failed")

    try:
        result = subprocess.run(
            ["crontab", "-l"],
            capture_output=True,
            text=True,
            timeout=5,
        )
        root_cron = result.stdout
        check(
            "Root crontab clean (no pipeline)",
            "refresh_pipeline" not in root_cron,
            "still in root crontab!"
            if "refresh_pipeline" in root_cron
            else "correct",
        )
    except (subprocess.TimeoutExpired, FileNotFoundError):
        check(
            "Root crontab clean",
            True,
            "crontab -l failed (may not be root)",
        )
    print()

    # ── 7. Symlinks ──
    # Everything Caddy serves is a symlink from SYMLINK_DIR into the service
    # account's data directory; the deployment guide creates them. Each one is
    # checked here so a missing link is a failed check rather than something
    # an operator is meant to remember.
    print("7. Data serving symlinks")
    for name in SERVED_LINKS:
        link = SYMLINK_DIR / name
        if link.is_symlink():
            target = os.readlink(link)
            check(
                f"{name} symlink → service user",
                SERVICE_USER in target,
                target,
            )
        else:
            check(f"{name} symlink exists", False)

    for name in SERVED_DIRS:
        served = SYMLINK_DIR / name
        if served.is_dir() and not served.is_symlink():
            owner = pwd.getpwuid(served.stat().st_uid).pw_name
            check(
                f"{name}/ writable by service user",
                owner == SERVICE_USER,
                f"owned by {owner}",
            )
        elif served.is_symlink():
            check(
                f"{name}/ is a real directory, not a link",
                False,
                "a link here means the producing script was not pointed at "
                "the served path",
            )
        else:
            check(f"{name}/ exists", False)

    check_withdrawn()

    # Caddy traversal
    if SERVICE_HOME.exists():
        mode = SERVICE_HOME.stat().st_mode
        others_exec = bool(mode & 0o001)
        check(
            "Home directory has o+x (Caddy traversal)",
            others_exec,
            f"mode={oct(mode)}",
        )
    print()

    # ── 8. Root SSH key cleanup ──
    print("8. SSH key hygiene")
    root_key = Path("/root/.ssh/id_ed25519")
    check(
        "Personal SSH key removed from /root",
        not root_key.exists(),
        "still exists!" if root_key.exists() else "removed",
    )

    deploy_key = SERVICE_HOME / ".ssh" / "id_ed25519"
    check(
        "Deploy key exists for service user",
        deploy_key.is_file(),
        str(deploy_key),
    )
    print()

    # ── 9. Named user accounts (C-87) ──
    print("9. Named user accounts")
    try:
        sudo_group = grp.getgrnam("sudo")
        sudo_members = sudo_group.gr_mem
    except KeyError:
        sudo_members = []

    # Exclude root and the service account from "named admins"
    named_admins = [
        u for u in sudo_members if u not in ("root", SERVICE_USER)
    ]

    check(
        "At least one named admin account exists",
        len(named_admins) > 0,
        f"found: {named_admins}" if named_admins else "none",
    )

    for user in named_admins:
        # Check password is set (not locked, not "no password")
        try:
            result = subprocess.run(
                ["passwd", "-S", user],
                capture_output=True,
                text=True,
                timeout=5,
            )
            parts = result.stdout.split()
            pw_status = parts[1] if len(parts) >= 2 else "?"
            check(
                f"{user}: password is set",
                pw_status == "P",
                f"status={pw_status}"
                + (" (locked or no password)"
                   if pw_status != "P" else ""),
            )
        except (subprocess.TimeoutExpired, FileNotFoundError):
            check(f"{user}: password check", False, "passwd -S failed")

        # Check SSH key is installed
        try:
            user_pw = pwd.getpwnam(user)
            auth_keys = Path(user_pw.pw_dir) / ".ssh" / "authorized_keys"
            check(
                f"{user}: SSH authorized_keys exists",
                auth_keys.is_file(),
                str(auth_keys),
            )
        except KeyError:
            check(f"{user}: home directory check", False, "user not found")
    print()

    # ── Summary ──
    total = passed + failed
    print("=" * 60)
    print(f"RESULT: {passed}/{total} checks passed")
    if failed > 0:
        print(f"        {failed} checks FAILED")
        print("        Fix failed checks before granting 2nd user access.")
    else:
        print("        Server hardening complete (Phase 6.1 + 6.2).")
    print("=" * 60)

    return 0 if failed == 0 else 1


if __name__ == "__main__":
    sys.exit(main())
