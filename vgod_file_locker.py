
import os
import sys
import json
import time
import uuid
import tempfile
from pathlib import Path

from cryptography.fernet import Fernet, InvalidToken

# ================= COLORS =================

G = "\033[92m"
R = "\033[91m"
C = "\033[96m"
Y = "\033[93m"
M = "\033[95m"
W = "\033[97m"
X = "\033[0m"

# ================= DIRECTORIES =================

BASE = Path.home() / "VGOD_LOCKER"
VAULT = BASE / "encrypted"
KEYS = BASE / "recovery_keys"
JOBS = BASE / "jobs"

for folder in (BASE, VAULT, KEYS, JOBS):
    folder.mkdir(parents=True, exist_ok=True)

try:
    BASE.chmod(0o700)
    KEYS.chmod(0o700)
    JOBS.chmod(0o700)
except OSError:
    pass


# ================= UTILITIES =================

def banner():
    os.system("cls" if os.name == "nt" else "clear")

    print(C + r"""
██╗   ██╗ ██████╗  ██████╗ ██████╗
██║   ██║██╔════╝ ██╔═══██╗██╔══██╗
██║   ██║██║  ███╗██║   ██║██║  ██║
╚██╗ ██╔╝██║   ██╗██║   ██║██║  ██║
 ╚████╔╝ ╚██████╔╝╚██████╔╝██████╔╝
  ╚═══╝   ╚═════╝  ╚═════╝ ╚═════╝
          VGOD LOCKER v3.1
""" + X)

    print(Y + "       FILE SECURITY MANAGEMENT" + X)
    print()


def animate(name):
    for i in range(21):
        bar = "█" * i + "░" * (20 - i)

        sys.stdout.write(
            f"\r{G}[{bar}] {i * 5}%{X}"
        )
        sys.stdout.flush()
        time.sleep(0.015)

    print("\n" + C + "[PROCESSED] " + W + name + X)


def is_inside(path, parent):
    try:
        path.relative_to(parent)
        return True
    except ValueError:
        return False


def save_job(job_path, data):
    temp = job_path.with_name(
        job_path.name + "." + uuid.uuid4().hex + ".tmp"
    )

    try:
        temp.write_text(json.dumps(data, indent=2), encoding="utf-8")
        temp.replace(job_path)
    finally:
        if temp.exists():
            temp.unlink()


def load_jobs():
    jobs = []

    for path in sorted(JOBS.glob("*.json")):
        try:
            data = json.loads(path.read_text(encoding="utf-8"))

            if (
                isinstance(data, dict)
                and isinstance(data.get("files"), list)
                and data.get("folder")
            ):
                jobs.append((path, data))

        except (OSError, ValueError):
            continue

    return jobs


def create_key():
    key = Fernet.generate_key()

    filename = (
        "VGOD_RECOVERY_" + str(time.time_ns()) + ".key"
    )

    path = KEYS / filename
    path.write_bytes(key)

    try:
        path.chmod(0o600)
    except OSError:
        pass

    return key, path


def get_cipher():
    raw = input("Enter recovery key file path: ").strip()

    if not raw:
        print(R + "Recovery key required." + X)
        return None

    try:
        key_path = Path(raw).expanduser()
        key = key_path.read_bytes()

        return Fernet(key)

    except Exception:
        print(R + "Invalid recovery key file." + X)
        return None


def safe_relative(value):
    path = Path(value)

    if path.is_absolute() or ".." in path.parts:
        return None

    return path


# ================= ENCRYPTION =================

def encrypt_folder():
    raw = input("Enter folder path to protect: ").strip()

    if not raw:
        print(R + "Folder path required." + X)
        return

    try:
        source = Path(raw).expanduser().resolve(strict=True)
        locker = BASE.resolve()

    except OSError:
        print(R + "Invalid folder path." + X)
        return

    if not source.is_dir():
        print(R + "Selected path is not a folder." + X)
        return

    if source == Path(source.anchor):
        print(R + "Filesystem root cannot be encrypted." + X)
        return

    # Prevent encrypting the locker itself or its parent.
    if is_inside(source, locker) or is_inside(locker, source):
        print(R + "VGOD LOCKER directory or its parent cannot be encrypted." + X)
        return

    files = []

    for file in source.rglob("*"):

        if file.is_symlink() or not file.is_file():
            continue

        try:
            resolved = file.resolve(strict=True)

            if not is_inside(resolved, source):
                continue

            if is_inside(resolved, locker):
                continue

            if file.name.endswith(".vgod"):
                continue

            files.append(file)

        except OSError:
            continue

    if not files:
        print(Y + "No eligible files found." + X)
        return

    print(Y + f"\nFound {len(files)} files." + X)

    print(R + "\nWARNING: REAL FILE ENCRYPTION" + X)
    print(R + "Original files will be removed after successful encryption." + X)
    print(Y + "Without the recovery key, encrypted files cannot be restored." + X)

    confirm = input(
        "\nType ENCRYPT to continue: "
    ).strip()

    if confirm != "ENCRYPT":
        print(Y + "Encryption cancelled." + X)
        return

    key, key_path = create_key()
    cipher = Fernet(key)

    job_id = uuid.uuid4().hex
    job_path = JOBS / (job_id + ".json")

    data = {
        "id": job_id,
        "folder": str(source),
        "files": []
    }

    success = 0

    print(C + "\nEncrypting actual files..." + X)

    for file in files:

        output = file.with_name(file.name + ".vgod")

        temp = file.with_name(
            file.name + "." + uuid.uuid4().hex + ".tmp"
        )

        try:
            if output.exists():
                print(Y + "Skipped existing file: " + file.name + X)
                continue

            original = file.read_bytes()
            encrypted = cipher.encrypt(original)

            temp.write_bytes(encrypted)

            # Verify encrypted data before replacing original.
            check = cipher.decrypt(temp.read_bytes())

            if check != original:
                raise ValueError("Encryption verification failed")

            temp.replace(output)

            # Save recovery metadata before deleting plaintext.
            relative = str(output.relative_to(source))

            data["files"].append(relative)
            save_job(job_path, data)

            # Delete original only after successful verification.
            file.unlink()

            success += 1
            animate(relative)

        except Exception as error:
            print(
                R + "\nFailed: " + file.name +
                " - " + str(error) + X
            )

        finally:
            if temp.exists():
                try:
                    temp.unlink()
                except OSError:
                    pass

    print(G + "\n========== ENCRYPTION RESULT ==========" + X)
    print("Successfully encrypted:", success)
    print("Protected folder:", source)

    if success:
        print(G + "\nRECOVERY KEY GENERATED" + X)
        print(Y + "Key file:", key_path, X)
        print(C + "Key location:", key_path.parent, X)
        print("Use Option 4 to view or export your key.")
        print("Use Option 3 to restore your files.")

    else:
        job_path.unlink(missing_ok=True)
        key_path.unlink(missing_ok=True)
        print(R + "No files were successfully encrypted." + X)


# ================= LOCKED FILES =================

def list_locked():
    jobs = load_jobs()

    print(R + "\n========== VGOD LOCKED FILES ==========" + X)

    if not jobs:
        print(Y + "No encrypted folders found." + X)
        return

    for index, (job_path, data) in enumerate(jobs, 1):

        print(
            C + f"\n[{index}] LOCKED FOLDER: " +
            data["folder"] + X
        )

        for filename in data["files"]:
            print(R + "  [LOCKED] " + filename + X)

        print("Encrypted files:", len(data["files"]))


# ================= DECRYPTION =================

def decrypt_vault():
    jobs = load_jobs()

    if not jobs:
        print(Y + "No encrypted folders found." + X)
        return

    list_locked()

    value = input(
        "\nSelect folder number (0 = back): "
    ).strip()

    if value == "0":
        return

    if not value.isdigit() or not 1 <= int(value) <= len(jobs):
        print(R + "Invalid selection." + X)
        return

    job_path, data = jobs[int(value) - 1]

    cipher = get_cipher()

    if cipher is None:
        return

    source = Path(data["folder"])

    if not source.is_dir():
        print(R + "Original folder is unavailable." + X)
        return

    # Validate the key before starting restoration.
    first_valid = None

    for item in data["files"]:
        rel = safe_relative(item)

        if rel is None or rel.suffix != ".vgod":
            continue

        encrypted = source / rel

        if encrypted.is_symlink() or not encrypted.is_file():
            continue

        try:
            cipher.decrypt(encrypted.read_bytes())
            first_valid = item
            break

        except InvalidToken:
            continue

        except OSError:
            continue

    if first_valid is None:
        print(R + "Could not verify this key against an encrypted file." + X)
        print(Y + "Wrong key, missing files or corrupted data." + X)
        return

    confirm = input(
        "\nType DECRYPT to restore files: "
    ).strip()

    if confirm != "DECRYPT":
        print(Y + "Decryption cancelled." + X)
        return

    restored = 0
    remaining = []

    print(C + "\nRestoring original files..." + X)

    for item in list(data["files"]):

        rel = safe_relative(item)

        if rel is None or rel.suffix != ".vgod":
            print(R + "Unsafe file path rejected." + X)
            remaining.append(item)
            continue

        encrypted = source / rel

        try:
            if encrypted.is_symlink() or not encrypted.is_file():
                print(Y + "Missing encrypted file: " + item + X)
                remaining.append(item)
                continue

            # Check destination stays inside original folder.
            if not is_inside(encrypted.parent.resolve(), source.resolve()):
                print(R + "Unsafe destination rejected." + X)
                remaining.append(item)
                continue

            output = encrypted.with_name(encrypted.name[:-5])

            if output.exists():
                print(Y + "Original already exists: " + output.name + X)
                remaining.append(item)
                continue

            temp = output.with_name(
                output.name + "." + uuid.uuid4().hex + ".tmp"
            )

            try:
                decrypted = cipher.decrypt(encrypted.read_bytes())

                temp.write_bytes(decrypted)
                temp.replace(output)

                # Remove encrypted file only after successful restore.
                encrypted.unlink()

                restored += 1
                animate(output.name)

            finally:
                if temp.exists():
                    temp.unlink()

        except InvalidToken:
            print(R + "Wrong key or corrupted file: " + item + X)
            remaining.append(item)

        except Exception as error:
            print(R + "Restore error: " + str(error) + X)
            remaining.append(item)

    data["files"] = remaining

    if remaining:
        save_job(job_path, data)
    else:
        job_path.unlink(missing_ok=True)

    print(G + "\n========== RESTORATION RESULT ==========" + X)
    print("Successfully restored:", restored)
    print("Remaining encrypted files:", len(remaining))
    print("Restored folder:", source)


# ================= RECOVERY KEY MANAGER =================

def recover_keys():
    print(C + "\n========== VGOD RECOVERY KEY MANAGER ==========" + X)

    keys = sorted(KEYS.glob("*.key"))

    if not keys:
        print(Y + "No recovery keys found." + X)
        return

    print(G + "\nSaved Recovery Keys:" + X)

    for index, key in enumerate(keys, 1):
        print(f"\n{Y}[{index}] {key.name}{X}")
        print("Location:", key)

    print("\nTotal keys:", len(keys))

    value = input(
        "\nSelect key number to view/export (0 = back): "
    ).strip()

    if value == "0":
        return

    if not value.isdigit() or not 1 <= int(value) <= len(keys):
        print(R + "Invalid selection." + X)
        return

    selected = keys[int(value) - 1]

    try:
        key_data = selected.read_bytes()

        # Verify key format before displaying.
        Fernet(key_data)

        print(G + "\n========== RECOVERY KEY ==========" + X)
        print("File:", selected.name)
        print("Saved location:", selected)
        print(Y + "\nYour Recovery Key:" + X)
        print(G + key_data.decode("ascii") + X)

        print(R + "\nKeep this key private and secure." + X)

        choice = input(
            "\nExport this key? (y/n): "
        ).strip().lower()

        if choice != "y":
            return

        destination = input(
            "Enter destination folder path: "
        ).strip()

        if not destination:
            print(R + "Destination required." + X)
            return

        dest = Path(destination).expanduser().resolve()

        if not dest.is_dir():
            print(R + "Destination folder does not exist." + X)
            return

        target = dest / selected.name

        if target.exists():
            print(R + "File already exists. Export cancelled." + X)
            return

        target.write_bytes(key_data)

        try:
            target.chmod(0o600)
        except OSError:
            pass

        print(G + "\nRECOVERY KEY EXPORTED SUCCESSFULLY" + X)
        print("New location:", target)

    except Exception as error:
        print(R + "Key access error: " + str(error) + X)


# ================= MAIN MENU =================

def menu():
    while True:
        banner()

        print(G + "[1] Encrypt folder & files" + X)
        print(R + "[2] View locked folders & files" + X)
        print(M + "[3] Decrypt with recovery key" + X)
        print(C + "[4] View / Recover / Export recovery keys" + X)
        print(Y + "[5] Exit" + X)

        choice = input("\nVGOD@LOCKER > ").strip()

        if choice == "1":
            encrypt_folder()

        elif choice == "2":
            list_locked()

        elif choice == "3":
            decrypt_vault()

        elif choice == "4":
            recover_keys()

        elif choice == "5":
            print(G + "VGOD LOCKER CLOSED." + X)
            break

        else:
            print(R + "Invalid option." + X)

        input("\nPress ENTER to continue...")


if __name__ == "__main__":
    try:
        menu()
    except KeyboardInterrupt:
        print("\n" + Y + "VGOD LOCKER INTERRUPTED." + X)
        sys.exit(0)
