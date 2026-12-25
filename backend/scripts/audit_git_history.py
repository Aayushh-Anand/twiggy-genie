"""Local, conservative Git history secret scan; prints blob IDs/paths, never values.
Not a substitute for a dedicated scanner and manual review.
"""
import re
import subprocess
from pathlib import Path

PATTERNS = {
    "Google API key": re.compile(rb"AIza[0-9A-Za-z_-]{35}"),
    "GitHub token": re.compile(rb"(?:gh[pousr]_[A-Za-z0-9]{30,}|github_pat_[A-Za-z0-9_]{40,})"),
    "private key": re.compile(rb"-----BEGIN (?:RSA |EC |OPENSSH |ENCRYPTED )?PRIVATE KEY-----"),
    "JWT-looking credential": re.compile(rb"eyJ[A-Za-z0-9_-]{10,}\.eyJ[A-Za-z0-9_-]{10,}\.[A-Za-z0-9_-]{20,}"),
    "AWS access key": re.compile(rb"(?:AKIA|ASIA)[A-Z0-9]{16}"),
    "database credentials": re.compile(rb"(?i)postgres(?:ql)?(?:\+psycopg)?://[^\s:/]+:[^\s@]+@[^\s/]+"),
    "assigned sensitive variable": re.compile(rb"(?im)^\s*(?:export\s+)?(?:JWT_SECRET_KEY|GEMINI_API_KEY|DATABASE_PASSWORD|PASSWORD|API_KEY)\s*=\s*[^\r\n#]{4,}"),
}
PLACEHOLDERS = (b"change_me", b"replace_", b"your_password", b"your_", b"placeholder",
                b"example", b"test-secret", b"test_secret", b"dummy", b"postgres:postgres@", b"postgres:password@")


def main():
    root = subprocess.check_output(["git", "rev-parse", "--show-toplevel"], text=True).strip()
    # Includes all local branches/tags/remotes accessible in the cloned repository.
    objects = subprocess.check_output(["git", "rev-list", "--objects", "--all"], cwd=root)
    names = {}
    for line in objects.splitlines():
        oid, _, name = line.partition(b" ")
        names[oid] = name
    hits = []
    with subprocess.Popen(["git", "cat-file", "--batch"], cwd=root, stdin=subprocess.PIPE,
                          stdout=subprocess.PIPE) as proc:
        for oid, name in names.items():
            if not name:
                continue
            proc.stdin.write(oid + b"\n")
            proc.stdin.flush()
            header = proc.stdout.readline().split()
            if len(header) != 3:
                raise RuntimeError("Unexpected git object header.")
            size = int(header[2])
            data = proc.stdout.read(size)
            proc.stdout.read(1)
            if header[1] != b"blob" or b"\0" in data:
                continue
            path = name.decode("utf-8", errors="replace")
            basename = Path(path).name
            if basename == ".env" or (basename.startswith(".env.") and basename != ".env.example"):
                hits.append((oid.decode()[:12], path, "environment file in history"))
            for label, pattern in PATTERNS.items():
                for m in pattern.finditer(data):
                    if label in {"database credentials", "assigned sensitive variable"} and any(
                        placeholder in m.group().lower() for placeholder in PLACEHOLDERS
                    ):
                        continue
                    hits.append((oid.decode()[:12], path, label))
                    break
        proc.stdin.close()
        proc.wait()
        if proc.returncode:
            raise RuntimeError("git cat-file failed")
    if hits:
        print("Potential sensitive objects found. Review locally; rotate genuine secrets and remove them from history before submission.")
        for oid, path, label in hits:
            print(f"{oid} {path}: {label}")
        return 1
    print("No matches in reachable text blobs using these patterns. Still review GitHub secret scanning and any binary/archive history.")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
