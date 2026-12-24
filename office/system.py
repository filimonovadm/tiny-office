"""Everything that differs between macOS, Linux and Windows."""
import os
import shutil
import signal
import subprocess
import sys
import time
from pathlib import Path

WINDOWS = os.name == "nt"
if WINDOWS:
    import ctypes
    import msvcrt
else:
    import fcntl

AGAIN = 75   # exit code: start the game once more
# What programs need to find their files, the network and the saved login. Everything else stays with us.
KEEP = ("HOME", "PATH", "USER", "LOGNAME", "SHELL", "TMPDIR", "SSH_AUTH_SOCK", "GH_CONFIG_DIR",
        "XDG_CONFIG_HOME", "XDG_DATA_HOME", "XDG_RUNTIME_DIR", "DBUS_SESSION_BUS_ADDRESS",
        "SYSTEMROOT", "SYSTEMDRIVE", "WINDIR", "COMSPEC", "PATHEXT", "TEMP", "TMP", "USERPROFILE", "USERNAME", "HOMEDRIVE",
        "HOMEPATH", "APPDATA", "LOCALAPPDATA", "PROGRAMDATA", "PROGRAMFILES", "PROGRAMFILES(X86)", "PROGRAMW6432",
        "CLAUDE_CODE_GIT_BASH_PATH", "PYTHONUTF8")


def watch_over(script):
    """Windows only: run the game as a child process with UTF-8 files, and start it again after an update."""
    env = os.environ | {"PYTHONUTF8": "1", "TINY_OFFICE_CHILD": "1"}
    try:
        while (code := subprocess.call([sys.executable, script], env=env)) == AGAIN:
            env["NO_BROWSER"] = "1"
    except KeyboardInterrupt:
        code = 0
    sys.exit(code)


def restart(script):
    if WINDOWS:
        os._exit(AGAIN)
    os.environ["NO_BROWSER"] = "1"
    os.execv(sys.executable, [sys.executable, script])


def kill_tree(p):
    """The program and everything it has started."""
    if WINDOWS:
        subprocess.run(["taskkill", "/T", "/F", "/PID", str(p.pid)], capture_output=True)
        p.kill()
    else:
        os.killpg(p.pid, signal.SIGKILL)


def alive(pid):
    if not isinstance(pid, int):
        return False
    if WINDOWS:   # os.kill would end the process there
        kernel = ctypes.WinDLL("kernel32", use_last_error=True)
        kernel.OpenProcess.restype = ctypes.c_void_p
        handle = kernel.OpenProcess(0x1000, False, pid)
        if not handle:
            return False
        code = ctypes.c_ulong()
        kernel.GetExitCodeProcess(ctypes.c_void_p(handle), ctypes.byref(code))
        kernel.CloseHandle(ctypes.c_void_p(handle))
        return code.value == 259   # still active
    try:
        os.kill(pid, 0)
        return True
    except OSError:
        return False


def lock(file):
    """Hold the file until this process ends. False: somebody else holds it."""
    try:
        if WINDOWS:
            msvcrt.locking(file.fileno(), msvcrt.LK_NBLCK, 1)
        else:
            fcntl.flock(file, fcntl.LOCK_EX | fcntl.LOCK_NB)
        return True
    except OSError:
        return False


def swap(new, old):
    """Put the finished file in place of the old one. Windows refuses while somebody is reading it."""
    for wait in (.02, .05, .1, .2, .4, 0):
        try:
            return new.replace(old)
        except PermissionError:
            if not WINDOWS or not wait:
                raise
            time.sleep(wait)


def bash():
    """On Windows only the one that comes with git: the other opens a separate Linux."""
    if not WINDOWS:
        return shutil.which("bash")
    git = shutil.which("git")
    return next((str(p / "bin" / "bash.exe") for p in Path(git).resolve().parents if (p / "bin" / "bash.exe").exists()), None) if git else None


awake, refused = None, False


def stay_awake(wanted):
    """Keep the computer from falling asleep while somebody has work. Always call it from the same thread."""
    global awake, refused
    if WINDOWS:
        if wanted != bool(awake):
            ctypes.windll.kernel32.SetThreadExecutionState(0x80000001 if wanted else 0x80000000)
            awake = wanted
        return
    on = awake is not None and awake.poll() is None
    if wanted and not on:
        if awake is not None and awake.returncode:   # this system does not allow it: ask once, not every ten seconds
            refused = True
        me = str(os.getpid())
        if refused:
            return
        if shutil.which("caffeinate"):
            cmd = ["caffeinate", "-is", "-w", me]
        elif shutil.which("systemd-inhibit"):
            cmd = ["systemd-inhibit", "--what=idle:sleep", "--who=Tiny office", "--why=Agents have work", "tail", f"--pid={me}", "-f", "/dev/null"]
        else:
            refused = True
            return
        awake = subprocess.Popen(cmd, stdin=subprocess.DEVNULL, stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
    elif on and not wanted:
        let_sleep()


def let_sleep():
    global awake
    if awake:
        awake.terminate()
        awake.wait()
        awake = None


def how_to_get():
    """Commands that install what is missing."""
    if WINDOWS:
        return {"claude": "irm https://claude.ai/install.ps1 | iex", "gh": "winget install GitHub.cli"}
    return {"claude": "curl -fsSL https://claude.ai/install.sh | bash",
            "gh": "brew install gh" if sys.platform == "darwin" else "https://cli.github.com"}
