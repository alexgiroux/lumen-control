"""Valeurs « informations sur le système » du Kraken V4 Pro (CPU, températures, GPU, mémoire, heure, batterie du PC).

Le boîtier dessine lui-même les chiffres ; c'est l'ordinateur qui les lui envoie une fois par seconde
(capture de Synapse : commande « 17 09 » de 40 octets = 8 enregistrements de 5 octets) :
  01 cpu% 00 00 00 | 02 00 tempCPU 00 00 | 03 gpu% 00 00 00 | 04 00 tempGPU 00 00 |
  05 mémoire% 00 00 00 | 06 (date : toujours à zéro chez Synapse) | 07 heure minute seconde 02 | 08 batterie% 00 00 00
Les pourcentages sont dans l'octet 1, les températures dans l'octet 2. La mémoire à 0 sous Windows est un défaut de
Synapse ; ici elle est lue pour de vrai (/proc/meminfo)."""
import glob
import shutil
import subprocess
import time
from pathlib import Path

import rc_kraken as kr

CPU_SENSORS = ("coretemp", "k10temp", "zenpower", "cpu_thermal", "x86_pkg_temp")


def _read(path, default=None):
    try:
        return Path(path).read_text().strip()
    except OSError:
        return default


def _clamp(v, hi=100):
    try:
        return max(0, min(hi, int(round(v))))
    except (TypeError, ValueError):
        return 0


class SysMon:
    """Lit les valeurs du système sous Linux (sans dépendance externe)."""

    def __init__(self, proc="/proc", sys_root="/sys"):
        self.proc, self.sys = proc, sys_root
        self._prev = None
        self._gpu_cache = (0.0, (0, 0))

    def cpu_percent(self):
        line = (_read(f"{self.proc}/stat", "") or "").splitlines()[:1]
        if not line:
            return 0
        v = [int(x) for x in line[0].split()[1:9]]
        total, idle = sum(v), v[3] + v[4]
        prev, self._prev = self._prev, (total, idle)
        if not prev or total <= prev[0]:
            return 0
        return _clamp(100.0 * (1 - (idle - prev[1]) / (total - prev[0])))

    def mem_percent(self):
        info = {}
        for ln in (_read(f"{self.proc}/meminfo", "") or "").splitlines():
            k, _, rest = ln.partition(":")
            try:
                info[k] = int(rest.split()[0])
            except (ValueError, IndexError):
                pass
        total = info.get("MemTotal", 0)
        if not total:
            return 0
        return _clamp(100.0 * (total - info.get("MemAvailable", info.get("MemFree", 0))) / total)

    def cpu_temp(self):
        best = None
        for h in sorted(glob.glob(f"{self.sys}/class/hwmon/hwmon*")):
            if _read(f"{h}/name", "") not in CPU_SENSORS:
                continue
            for f in sorted(glob.glob(f"{h}/temp*_input")):
                label = _read(f.replace("_input", "_label"), "") or ""
                val = _read(f)
                if val and val.lstrip("-").isdigit():
                    t = int(val) / 1000.0
                    if label.startswith(("Package", "Tctl", "Tdie")):
                        return _clamp(t, 255)
                    best = best if best is not None else t
        if best is None:
            for z in sorted(glob.glob(f"{self.sys}/class/thermal/thermal_zone*")):
                if _read(f"{z}/type", "") in CPU_SENSORS:
                    val = _read(f"{z}/temp")
                    if val and val.lstrip("-").isdigit():
                        return _clamp(int(val) / 1000.0, 255)
        return _clamp(best, 255) if best is not None else 0

    def gpu(self):
        """(utilisation %, température °C) : NVIDIA via nvidia-smi, sinon AMD via sysfs, sinon (0, 0)."""
        now = time.monotonic()
        if now - self._gpu_cache[0] < 2.0:
            return self._gpu_cache[1]
        res = (0, 0)
        if shutil.which("nvidia-smi"):
            try:
                out = subprocess.run(["nvidia-smi", "--query-gpu=utilization.gpu,temperature.gpu",
                                      "--format=csv,noheader,nounits"], capture_output=True, text=True, timeout=1.5)
                a, b = out.stdout.splitlines()[0].split(",")
                res = (_clamp(float(a)), _clamp(float(b), 255))
            except (OSError, subprocess.SubprocessError, ValueError, IndexError):
                pass
        else:
            for d in sorted(glob.glob(f"{self.sys}/class/drm/card[0-9]/device")):
                busy = _read(f"{d}/gpu_busy_percent")
                if busy is None:
                    continue
                temps = glob.glob(f"{d}/hwmon/hwmon*/temp1_input")
                t = _read(temps[0]) if temps else None
                res = (_clamp(float(busy)), _clamp(int(t) / 1000.0, 255) if t and t.isdigit() else 0)
                break
        self._gpu_cache = (now, res)
        return res

    def battery(self):
        for b in sorted(glob.glob(f"{self.sys}/class/power_supply/BAT*")):
            cap = _read(f"{b}/capacity")
            if cap and cap.isdigit():
                return _clamp(int(cap))
        return 0

    def sample(self):
        gpu, gpu_t = self.gpu()
        return {"cpu": self.cpu_percent(), "cpu_temp": self.cpu_temp(), "gpu": gpu, "gpu_temp": gpu_t,
                "mem": self.mem_percent(), "batt": self.battery()}


def payload(vals, now=None, unit="C"):
    """Les 40 octets de la commande « 17 09 »."""
    now = now or time.localtime()[3:6]
    temp = (lambda c: _clamp(c * 9 / 5 + 32, 255)) if unit == "F" else (lambda c: _clamp(c, 255))
    recs = [
        (1, _clamp(vals.get("cpu", 0)), 0, 0, 0),
        (2, 0, temp(vals.get("cpu_temp", 0)), 0, 0),
        (3, _clamp(vals.get("gpu", 0)), 0, 0, 0),
        (4, 0, temp(vals.get("gpu_temp", 0)), 0, 0),
        (5, _clamp(vals.get("mem", 0)), 0, 0, 0),
        (6, 0, 0, 0, 0),
        (7, now[0] % 24, now[1] % 60, now[2] % 60, 2),
        (8, _clamp(vals.get("batt", 0)), 0, 0, 0),
    ]
    return bytes(b for r in recs for b in r)


def send_values(mon, unit="C", path=None):
    """Envoie les valeurs courantes au casque (à appeler une fois par seconde)."""
    import rc_kraken_home as kh
    return kr.send(kh._cmd(0x09, payload(mon.sample(), unit=unit)), path, wait_ack=False)
