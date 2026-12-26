"""Chroma : moteur du Visualizer (éclairage qui suit la musique) et sorties vers les appareils.

Audio : capture du son système via `parec` (moniteur de la sortie par défaut, PulseAudio / PipeWire),
analyse en bandes de fréquences (algorithme de Goertzel, sans dépendance).
Sorties : appareils OpenRazer (couleur unie, ~15 images/s) et tapis HyperFlux V2 (images de 6 x 22 diodes).
"""
import colorsys
import math
import shutil
import subprocess
import os
import threading
import time

RATE = 16000
BLOCK = 512                                    # 32 ms
BANDS = (60, 150, 400, 1000, 2500, 6000)       # Hz
MODES = (("volume", "Volume (couleur choisie)"), ("spectrum", "Spectre (couleur selon les fréquences)"),
         ("bass", "Basses (pulsation)"))


def goertzel(samples, freq, rate=RATE):
    """Énergie d'une fréquence dans le bloc."""
    n = len(samples)
    k = round(n * freq / rate)
    w = 2 * math.pi * k / n
    c = 2 * math.cos(w)
    s1 = s2 = 0.0
    for x in samples:
        s0 = x + c * s1 - s2
        s2, s1 = s1, s0
    return max(0.0, s1 * s1 + s2 * s2 - c * s1 * s2) / (n * n)


def analyse(samples):
    """(volume 0..1 brut, [énergie par bande]) pour un bloc de samples entiers 16 bits."""
    n = len(samples) or 1
    rms = math.sqrt(sum(x * x for x in samples) / n) / 32768.0
    return rms, [math.sqrt(goertzel(samples, f)) / 32768.0 for f in BANDS]


SPEC_BINS = 32
NOISE_GATE = 0.004        # volume (0..1) en dessous duquel on considère que rien ne joue (~ -48 dB)
PEAK_FLOOR = 0.02         # le gain automatique ne descend jamais sous ce niveau (sinon le bruit de fond est amplifié)
SP_FLOOR = 0.002


def spectrum(samples, n=SPEC_BINS):
    """n barres de fréquences (échelle logarithmique 50 Hz - 7 kHz), énergie brute. numpy si présent, sinon Goertzel."""
    lo, hi = 50.0, 7000.0
    freqs = [lo * (hi / lo) ** (i / (n - 1)) for i in range(n)]
    try:
        import numpy as np
        x = np.asarray(samples, dtype=float) * np.hanning(len(samples))
        mag = np.abs(np.fft.rfft(x)) / len(samples) / 32768.0
        idx = np.clip((np.asarray(freqs) * len(samples) / RATE).round().astype(int), 0, len(mag) - 1)
        return [float(mag[i]) for i in idx]
    except ImportError:
        blk = samples[-256:]
        return [math.sqrt(goertzel(blk, f)) / 32768.0 for f in freqs]


class Mapper:
    """Transforme les mesures audio en couleur (avec gain automatique et lissage)."""

    def __init__(self, mode="volume", color=(68, 214, 44), sensitivity=1.0):
        self.mode, self.color, self.sens = mode, tuple(color), sensitivity
        self.peak, self.level, self.bands = PEAK_FLOOR, 0.0, [0.0] * len(BANDS)

    def feed(self, rms, bands):
        self.peak = max(self.peak * 0.995, rms if rms >= NOISE_GATE else 0.0, PEAK_FLOOR)   # gain automatique
        v = min(1.0, rms / self.peak * self.sens)
        self.level = v if v > self.level else self.level * 0.80 + v * 0.20   # attaque rapide, retombée douce
        for i, b in enumerate(bands):
            nb = min(1.0, b / self.peak * self.sens * 2)
            self.bands[i] = nb if nb > self.bands[i] else self.bands[i] * 0.8 + nb * 0.2
        return self.rgb()

    def rgb(self):
        if self.mode == "bass":
            v = min(1.0, (self.bands[0] + self.bands[1]) ** 1.5)
            base = self.color
        elif self.mode == "spectrum":
            tot = sum(self.bands) or 1e-9
            pos = sum(i * b for i, b in enumerate(self.bands)) / tot / (len(BANDS) - 1)      # 0 graves .. 1 aigus
            r, g, b = colorsys.hsv_to_rgb(pos * 0.75, 1.0, 1.0)         # graves = rouge, aigus = violet
            base, v = (r * 255, g * 255, b * 255), self.level
        else:
            base, v = self.color, self.level
        return tuple(int(max(0, min(255, c * v))) for c in base)


class AudioSource:
    """Lit le son système avec parec ; `read()` renvoie un bloc de samples ou None."""

    def __init__(self, device=""):
        self.proc = None
        self.device = device or "@DEFAULT_MONITOR@"

    @staticmethod
    def available():
        return shutil.which("parec") is not None

    def start(self):
        self.proc = subprocess.Popen(
            ["parec", "-d", self.device, "--format=s16le", "--rate=%d" % RATE, "--channels=1",
             "--latency-msec=30"], stdout=subprocess.PIPE, stderr=subprocess.DEVNULL)

    def read(self):
        data = self.proc.stdout.read(BLOCK * 2) if self.proc else b""
        if len(data) < BLOCK * 2:
            return None
        import array
        a = array.array("h")
        a.frombytes(data)
        return list(a)

    def stop(self):
        if self.proc:
            self.proc.terminate()
            try:
                self.proc.wait(1)
            except subprocess.SubprocessError:
                self.proc.kill()
            self.proc = None


# ------------------------------------------------------------------ sorties
class OpenRazerSink:
    name = "openrazer"
    min_interval = 1 / 15

    def __init__(self, devices):
        self.devices = devices

    def show(self, rgb):
        for d in self.devices:
            try:
                d.fx.static(*rgb)
            except Exception:                           # noqa: BLE001 - appareil débranché, etc.
                pass


class MatSink:
    name = "tapis"
    min_interval = 0.12                                 # 6 lignes par image : ~6 images/s

    def __init__(self):
        import rc_hyperflux as hf
        import rc_hyperflux_lumiere as lum
        self.hf, self.lum, self.path = hf, lum, hf.find_hidraw()

    def show(self, rgb):
        if not self.path:
            return
        for rep in self.lum.frame_reports(self.lum.solid(rgb)):
            try:
                self.hf.exchange(self.path, rep)
            except Exception:                           # noqa: BLE001
                return


class Runner:
    """Fil d'exécution : audio -> couleur -> sorties."""

    def __init__(self, sinks, mapper, log=None):
        self.sinks, self.mapper, self.log = sinks, mapper, log or (lambda *_: None)
        self._stop = threading.Event()
        self.thread = None
        self.error = None
        self.level = 0.0

    def start(self):
        self._stop.clear()
        self.thread = threading.Thread(target=self._run, daemon=True)
        self.thread.start()

    def stop(self):
        self._stop.set()

    def running(self):
        return bool(self.thread and self.thread.is_alive())

    def _run(self):
        src = AudioSource()
        last = {id(s): 0.0 for s in self.sinks}
        try:
            src.start()
            while not self._stop.is_set():
                block = src.read()
                if block is None:
                    self.error = "plus de son : le flux audio s'est arrêté"
                    break
                rgb = self.mapper.feed(*analyse(block))
                self.level = self.mapper.level
                now = time.monotonic()
                for s in self.sinks:
                    if now - last[id(s)] >= s.min_interval:
                        last[id(s)] = now
                        s.show(rgb)
        except OSError as e:
            self.error = str(e)
        finally:
            src.stop()
            for s in self.sinks:
                s.show((0, 0, 0))


class MatKeeper:
    """Maintient une couleur unie sur le tapis (Synapse lui envoie des images en continu) jusqu'à stop()."""

    def __init__(self):
        self.rgb, self._stop, self.thread = (0, 0, 0), threading.Event(), None

    def set(self, rgb):
        self.rgb = tuple(rgb)
        if not (self.thread and self.thread.is_alive()):
            self._stop.clear()
            self.thread = threading.Thread(target=self._run, daemon=True)
            self.thread.start()

    def stop(self):
        self._stop.set()

    def _run(self):
        sink = MatSink()
        while not self._stop.is_set():
            sink.show(self.rgb)
            time.sleep(0.05)


class LevelMonitor:
    """Mesure le volume du son système et le range dans rc_chroma_effects.AUDIO (effet « Compteur audio »)."""

    def __init__(self, device=""):
        self._stop, self.thread, self.error = threading.Event(), None, None
        self.device = device

    def running(self):
        return bool(self.thread and self.thread.is_alive())

    def start(self):
        if self.running() or not AudioSource.available():
            return
        self._stop.clear()
        self.thread = threading.Thread(target=self._run, daemon=True)
        self.thread.start()

    def stop(self):
        self._stop.set()

    def _run(self):
        import rc_chroma_effects as fx
        src, peak, sp_peak = AudioSource(self.device), PEAK_FLOOR, SP_FLOOR
        try:
            src.start()
            while not self._stop.is_set():
                block = src.read()
                if block is None:
                    break
                rms, bands = analyse(block)
                if rms < NOISE_GATE:                                  # silence (bruit de fond, dither) : rien ne clignote
                    rms, bands = 0.0, [0.0] * len(bands)
                    block = [0] * len(block)
                peak = max(peak * 0.995, rms, PEAK_FLOOR)
                fx.AUDIO["raw"] = min(1.0, rms / peak)                 # pour le Visualizer
                fx.AUDIO["bands"] = [min(1.0, b / peak * 2) for b in bands]
                sp = spectrum(block)
                sp_peak = max(sp_peak * 0.998, max(sp), SP_FLOOR)
                fx.AUDIO["spec"] = [min(1.0, v / sp_peak) for v in sp]
                raw = rms / peak if fx.AUDIO["auto"] else min(1.0, rms * 6 * fx.AUDIO["amp"])
                fall = 0.02 + 0.5 / max(0.1, fx.AUDIO["decay"]) * 0.1          # affaiblissement : plus c'est grand, plus c'est lent
                lvl = fx.AUDIO["level"]
                fx.AUDIO["level"] = raw if raw > lvl else max(raw, lvl - fall)
        except OSError as e:
            self.error = str(e)
        finally:
            src.stop()
            fx.AUDIO["level"] = 0.0
            fx.AUDIO["raw"], fx.AUDIO["bands"], fx.AUDIO["spec"] = 0.0, [0.0] * 6, []
            self.thread = None


class StudioPlayer:
    """Envoie en continu les couleurs du Studio aux appareils (OpenRazer : matrice de LED ; tapis : 6 x 22)."""

    def __init__(self, studio, brightness=lambda: 1.0):
        self.studio, self.brightness = studio, brightness
        self._stop, self.thread, self.error = threading.Event(), None, None
        self.frames, self.status, self.info = 0, None, ""

    def running(self):
        return bool(self.thread and self.thread.is_alive())

    def start(self):
        if self.running():
            return
        self._stop.clear()
        self.thread = threading.Thread(target=self._run, daemon=True)
        self.thread.start()

    def stop(self):
        self._stop.set()

    @staticmethod
    def send_razer(dev, frame, k=1.0):
        """Matrice de LED si l'appareil en a une, sinon une couleur unie (la première LED)."""
        scale = lambda c: tuple(int(v * k) for v in c)                  # noqa: E731
        if dev.rows == 1 and dev.cols == 1 and "une seule couleur" in dev.note:
            dev.handle.fx.static(*scale(frame[0][0]))
            return
        adv = dev.handle.fx.advanced
        for r, row in enumerate(frame):
            for c, rgb in enumerate(row):
                try:
                    adv.matrix.set(r, c, scale(rgb))
                except AttributeError:
                    adv.matrix[r, c] = scale(rgb)
        adv.draw()

    KRAKEN_CHECK = 5.0           # s : entre deux vérifications que le casque affiche toujours nos images

    def _kraken_start(self, path):
        """Met le boîtier en mode « LED pilotées par l'ordinateur » : sans cela il accepte les images mais n'allume rien.
        Ensuite on LIT son état, et on ne reprend la main que s'il l'a vraiment perdue (casque éteint puis rallumé…) :
        renvoyer ces commandes pour rien peut relancer l'animation d'origine du casque."""
        import rc_kraken as kr
        now = time.monotonic()
        last_path, last = getattr(self, "_kraken_armed", None) or (None, 0.0)
        if path == last_path:
            if now - last < self.KRAKEN_CHECK:
                return
            self._kraken_armed = (path, now)
            state = kr.lights_state(path)
            if state == kr.LIGHTS_OURS:
                self._kraken_odd = None
            if state is None or state == kr.LIGHTS_OURS or state == getattr(self, "_kraken_odd", None):
                return
            self._kraken_note("reprise des LED, état lu (mode, effet) = %s" % (state,))
        try:
            kr.send(kr.lights_start(), path, timeout=0.2)
        except kr.KrakenError as e:
            raise OSError(str(e))
        self._kraken_armed = (path, now)
        state = kr.lights_state(path)
        self._kraken_note("LED prises en main, état lu (mode, effet) = %s" % (state,))
        self._kraken_odd = state if state != kr.LIGHTS_OURS else None      # casque qui répond autrement : ne pas insister

    @staticmethod
    def _kraken_note(text):
        import rc_common as rc
        try:
            with open(rc.CONFIG_DIR / "startup.log", "a") as f:
                f.write("%s casque : %s\n" % (time.strftime("%Y-%m-%d %H:%M:%S"), text))
        except OSError:
            pass

    def _kraken_stop(self):
        """Rend l'éclairage au boîtier à l'arrêt de l'envoi."""
        armed, self._kraken_armed = getattr(self, "_kraken_armed", None), None
        if armed:
            import rc_kraken as kr
            try:
                kr.send(kr.lights_stop(), armed[0], timeout=0.2)
            except kr.KrakenError:                                   # casque débranché : rien à rendre
                pass

    def send_kraken(self, d, k=1.0):
        """Boîtier du Kraken V4 Pro : une image de 9 zones par écriture sur son interface (comme Synapse, ~20 par s)."""
        import rc_chroma_model as cm
        import rc_kraken as kr
        path = kr.find_hidraw()
        if not path:
            raise OSError("boîtier Kraken introuvable (/dev/hidraw)")
        self._kraken_start(path)
        row = [tuple(int(v * k) for v in c) for c in self.studio.razer_frame(d)[0]]
        try:
            fd = os.open(path, os.O_RDWR | os.O_NONBLOCK)
        except OSError as e:
            raise OSError("accès au boîtier Kraken refusé : %s" % e)
        try:
            for _ in range(2):                                      # deux images par tour : ~20 par seconde
                os.write(fd, cm.kraken_report(row))
                time.sleep(0.04)
            self.info = "casque : rapports écrits sur " + path
        finally:
            os.close(fd)

    def send_via(self, sink, d, custom, k=1.0):
        """Souris / clavier appairés au tapis : mode image personnalisée (0F 02 ... 08) puis lignes « 0F 03 »."""
        if not sink.path:
            raise OSError("tapis introuvable (aucun hidraw)")
        def tid():                                                       # comme Synapse : compteur sur 5 bits + canal
            self._n = (getattr(self, "_n", 0) + 1) & 0x1F
            return d.channel | self._n
        def send(report, what):
            r = sink.hf.exchange_retry(sink.path, report)               # attend la réponse « terminé » comme Synapse
            self.status = r[0]
            self.info = "réponse du tapis 0x%02x" % r[0]
            if r[0] != 0x02:
                raise OSError("%s refusé par le tapis (état 0x%02x)" % (what, r[0]))
        if d.key not in custom:
            send(sink.hf.build_report(0x0F, 0x02, bytes([0, 0, 8, 0, 0, 0]), tid()), "mode image")
            custom.add(d.key)
        frame = self.studio.razer_frame(d)
        for r, row in enumerate(frame):
            args = bytes([0, 0, r, 0, d.cols - 1]) + b"".join(bytes(int(v * k) for v in c) for c in row)
            send(sink.hf.build_report(0x0F, 0x03, args, tid()), "image")

    def _run(self):
        mat, custom = None, set()
        t_mode = time.monotonic()
        try:
            while not self._stop.is_set():
                t0 = time.monotonic()
                if t0 - t_mode > 5 or t0 - t_mode < 0:      # après verrouillage / veille la souris et le clavier
                    custom.clear()                            # quittent le mode image : on le redemande
                    t_mode = t0
                k = max(0.0, min(1.0, self.brightness()))
                groups = {}                                      # appareils OpenRazer partagés (enceintes G / D)
                for d in self.studio.devices:
                    if d.controllable and d.backend == "razer" and d.handle is not None:
                        groups.setdefault(id(d.handle), []).append(d)
                done = set()
                for d in list(self.studio.devices):
                    if not d.controllable:
                        continue
                    try:
                        if d.backend == "razer" and d.handle is not None:
                            if id(d.handle) in done:
                                continue
                            done.add(id(d.handle))
                            grp = groups[id(d.handle)]
                            if len(grp) == 1 and not grp[0].offset and not grp[0].row_index:
                                self.send_razer(d, self.studio.razer_frame(d), k)
                            else:                                    # plusieurs appareils sur une même matrice (enceintes G / D)
                                rows = max(g.row_index + g.rows for g in grp)
                                cols = max(g.offset + g.cols for g in grp)
                                if grp[0].dims:
                                    rows, cols = max(rows, grp[0].dims[0]), max(cols, grp[0].dims[1])
                                frame = [[(0, 0, 0)] * cols for _ in range(rows)]
                                for g in grp:
                                    for r, row in enumerate(self.studio.razer_frame(g)):
                                        frame[g.row_index + r][g.offset:g.offset + g.cols] = row
                                self.send_razer(grp[0], frame, k)
                        elif d.backend == "via":
                            if mat is None:
                                mat = MatSink()
                            self.send_via(mat, d, custom, k)
                        elif d.backend == "kraken":
                            self.send_kraken(d, k)
                        elif d.backend == "mat":
                            if mat is None:
                                mat = MatSink()
                            for rep in mat.lum.frame_reports(self.studio.mat_frame(d, k)):
                                mat.hf.exchange(mat.path, rep)
                        self.frames += 1
                        self.error = None
                    except Exception as e:                      # noqa: BLE001 - appareil débranché, etc.
                        self.error = f"{d.name} : {e}"
                self._stop.wait(max(0.0, 0.1 - (time.monotonic() - t0)))
        finally:
            self._kraken_stop()
            self.thread = None
