#!/usr/bin/env python3
# -*- coding: utf-8 -*-
# Clonar-voz adaptado para Termux: servidor Flask, somente CPU.
# Mantem as rotas que a interface web original (static/) espera.
# Porta padrao 8081 para nao colidir com o VozIA ULTRA (5000).
from __future__ import annotations

import hashlib
import json
import os
import queue
import re
import shutil
import socket
import subprocess
import threading
import time
import traceback
import urllib.error
import urllib.request
import uuid
import wave
from datetime import datetime
from pathlib import Path

from flask import Flask, Response, jsonify, request, send_from_directory

BASE = Path(__file__).resolve().parent
DIR_MODELO = BASE / "modelo"
DIR_VOCES = BASE / "voces"
DIR_SALIDAS = BASE / "salidas"
DIR_TMP = BASE / ".tmp"
DIR_LOGS = BASE / "logs"
DIR_ESTATICO = BASE / "static"
ARQUIVO_CONFIG = BASE / "config.json"
for _d in (DIR_MODELO, DIR_VOCES, DIR_SALIDAS, DIR_TMP, DIR_LOGS):
    _d.mkdir(exist_ok=True)

IDIOMAS = {
    "pt": "Portugues", "es": "Espanol", "en": "Ingles", "zh": "Chino",
    "de": "Aleman", "it": "Italiano", "ja": "Japones", "ko": "Coreano",
    "fr": "Frances", "ru": "Ruso",
}
IDIOMA_NOME = {
    "pt": "portuguese", "es": "spanish", "en": "english", "zh": "chinese",
    "de": "german", "it": "italian", "ja": "japanese", "ko": "korean",
    "fr": "french", "ru": "russian",
}
PADRAO = {
    "binario": "", "modelo": "", "mmproj": "", "dispositivo": "cpu",
    "capas_gpu": 0, "hilos": 2, "contexto": 1024, "idioma": "pt", "top_k": 40,
    "top_p": 0.95, "temp": 0.7, "semilla": -1, "max_frames": 360,
    "chars_por_bloque": 120, "pausa_ms": 150,
}
MODELOS = {
    "1.7b": {
        "rotulo": "1.7B Q4_K_M + mmproj Q8_0 - 1,48 GB (original, pesado)",
        "repo": "ggml-org/Qwen3-TTS-12Hz-1.7B-Base-GGUF",
        "arquivos": [
            ("Qwen3-TTS-12Hz-1.7B-Base-Q4_K_M.gguf", 1035965280,
             "8d18c94acb2addd042f97da63c98be144eafa76d0d9495177eab65130cf85129"),
            ("mmproj-Qwen3-TTS-12Hz-1.7B-Base-Q8_0.gguf", 446422912,
             "6fd65188839bcd6ecc91b277ad471e22a0edfada4699a0fe82f1165c18cfcce2"),
        ],
    },
    "0.6b": {
        "rotulo": "0.6B Q4_K_M + mmproj BF16 - 1,12 GB (mais leve p/ celular)",
        "repo": "super-libre/Qwen3-TTS-12Hz-0.6B-Base-GGUF",
        "arquivos": [
            ("Qwen3-TTS-12Hz-0.6B-Base-Q4_K_M.gguf", 361028672,
             "f1767a8cb39928cc3012cfebd92ee2501b071a5aeaeae11903774d81aa331480"),
            ("mmproj-Qwen3-TTS-12Hz-0.6B-Base-bf16.gguf", 760588192,
             "c9064f17ad63b06db1ef8b94c4ef67b7985d38cb21a3f3c615b95da13eda73e9"),
        ],
    },
}

app = Flask(__name__)
app.config["MAX_CONTENT_LENGTH"] = 60 * 1024 * 1024
CERROJO = threading.Lock()
_cache = {}


def erro(mensagem, codigo=400):
    return jsonify({"detail": mensagem}), codigo


@app.errorhandler(413)
def grande_demais(_e):
    return erro("Audio de referencia acima de 60 MB. Use 10-15 segundos.", 413)


def cargar_config():
    cfg = dict(PADRAO)
    if ARQUIVO_CONFIG.exists():
        try:
            salva = json.loads(ARQUIVO_CONFIG.read_text("utf-8"))
            cfg.update({k: v for k, v in salva.items() if k in PADRAO})
        except (OSError, ValueError):
            pass
    cfg["dispositivo"] = "cpu"  # Termux: sem GPU utilizavel aqui
    return cfg


def guardar_config(cfg):
    ARQUIVO_CONFIG.write_text(json.dumps(cfg, indent=2, ensure_ascii=False), "utf-8")


def buscar_binario(cfg):
    if cfg.get("binario") and Path(cfg["binario"]).is_file():
        return cfg["binario"]
    achado = shutil.which("llama-tts")
    if achado:
        return achado
    for c in (Path.home() / "llama.cpp" / "build" / "bin" / "llama-tts",
              Path.home() / "bin-ia" / "llama-tts",
              BASE / "llama.cpp" / "build" / "bin" / "llama-tts"):
        if c.is_file() and os.access(c, os.X_OK):
            return str(c)
    return ""


def buscar_modelos(cfg):
    modelo = cfg.get("modelo") or ""
    mmproj = cfg.get("mmproj") or ""
    if modelo and mmproj:
        return modelo, mmproj
    ggufs = sorted(DIR_MODELO.glob("*.gguf"))
    auto_mm = next((g for g in ggufs if g.name.lower().startswith("mmproj")), None)
    auto_mo = next((g for g in ggufs if not g.name.lower().startswith("mmproj")), None)
    return (modelo or (str(auto_mo) if auto_mo else ""),
            mmproj or (str(auto_mm) if auto_mm else ""))


def ejecutar(cmd, timeout=25):
    try:
        r = subprocess.run(cmd, capture_output=True, timeout=timeout, text=True,
                           encoding="utf-8", errors="replace")
        return (r.stdout or "") + (r.stderr or "")
    except (OSError, subprocess.SubprocessError):
        return ""


def ayuda_binario(binario):
    if binario and binario not in _cache:
        _cache[binario] = ejecutar([binario, "--help"])
    return _cache.get(binario, "")


def version_binario(binario):
    if not binario:
        return ""
    clave = "v::" + binario
    if clave not in _cache:
        texto = ejecutar([binario, "--version"], timeout=20)
        m = re.search(r"version:\s*(\S+.*)", texto)
        _cache[clave] = m.group(1).strip() if m else next(
            (l.strip() for l in texto.splitlines() if l.strip()), "")
    return _cache[clave]


def soporta(binario):
    ayuda = ayuda_binario(binario)
    return bool(binario) and "--mmproj" in ayuda and "--tts-speaker-file" in ayuda


def duracion_wav(ruta):
    try:
        with wave.open(str(ruta), "rb") as w:
            return w.getnframes() / float(w.getframerate() or 1)
    except (OSError, wave.Error):
        return 0.0


def convertir_a_wav(origen, destino):
    if not shutil.which("ffmpeg"):
        if origen.suffix.lower() in (".wav", ".mp3"):
            shutil.copyfile(origen, destino)
            return None
        return "Falta o ffmpeg para converter este formato."
    r = subprocess.run(
        ["ffmpeg", "-y", "-hide_banner", "-loglevel", "error", "-i", str(origen),
         "-ac", "1", "-ar", "16000", "-c:a", "pcm_s16le", str(destino)],
        capture_output=True, text=True, encoding="utf-8", errors="replace")
    if r.returncode != 0 or not destino.exists():
        return "ffmpeg nao converteu o audio: " + (r.stderr or "")[:300]
    return None


def unir_wavs(partes, destino, pausa_ms):
    partes = [p for p in partes if p.exists() and p.stat().st_size > 44]
    if not partes:
        raise RuntimeError("O modelo nao gerou audio.")
    if len(partes) == 1:
        shutil.copyfile(partes[0], destino)
        return
    with wave.open(str(partes[0]), "rb") as w0:
        params = w0.getparams()
    silencio = b"\x00" * (int(params.framerate * pausa_ms / 1000)
                          * params.nchannels * params.sampwidth)
    with wave.open(str(destino), "wb") as salida:
        salida.setparams(params)
        for i, parte in enumerate(partes):
            with wave.open(str(parte), "rb") as w:
                salida.writeframes(w.readframes(w.getnframes()))
            if i < len(partes) - 1 and silencio:
                salida.writeframes(silencio)


def trocear(texto, maximo):
    texto = re.sub(r"\s+", " ", texto).strip()
    if not texto:
        return []
    if len(texto) <= maximo:
        return [texto]
    bloques, actual = [], ""
    for frase in re.split(r"(?<=[.!?…;:])\s+", texto):
        while len(frase) > maximo:
            corte = max(frase.rfind(",", 0, maximo), frase.rfind(" ", 0, maximo))
            if corte <= maximo // 2:
                corte = maximo
            if actual:
                bloques.append(actual.strip())
                actual = ""
            bloques.append(frase[:corte].strip())
            frase = frase[corte:].strip()
        if len(actual) + len(frase) + 1 <= maximo:
            actual = (actual + " " + frase).strip()
        else:
            if actual:
                bloques.append(actual.strip())
            actual = frase
    if actual:
        bloques.append(actual.strip())
    return [b for b in bloques if b]


# ---------------- interface ----------------
TRADUCOES = [
    ("Clonador de voz local", "Clonador de voz local (Termux)"),
    ("CPU y GPU · sin conexión", "somente CPU · sem conexao"),
    ("1 · Voz de referencia", "1 · Voz de referencia"),
    ("Sube o graba entre 5 y 15 segundos de voz limpia. Sin referencia, el modelo",
     "Envie ou grave de 5 a 15 segundos de voz limpa, sua ou com consentimento. Sem referencia, o modelo"),
    ("usa su voz por defecto.", "usa a voz padrao."),
    ("Biblioteca", "Biblioteca"), ("Grabar", "Gravar"), ("Subir", "Enviar"),
    ("Nombre de la voz", "Nome da voz"),
    ("Transcripción del audio (opcional, mejora la clonación)",
     "Transcricao do audio (opcional)"),
    ("Guardar voz", "Guardar voz"), ("Añadir a la biblioteca", "Adicionar a biblioteca"),
    ("2 · Texto a sintetizar", "2 · Texto para sintetizar"),
    ("Escribe aquí lo que quieres que diga la voz…", "Escreva aqui o que a voz deve dizer..."),
    ("Insertar ejemplo", "Inserir exemplo"), ("Idioma", "Idioma"),
    ("Procesamiento", "Processamento"), ("Ajustes avanzados", "Ajustes avancados"),
    ("Generar audio", "Gerar audio"), ("Cancelar", "Cancelar"),
    ("3 · Audios generados", "3 · Audios gerados"),
    ("Descargar WAV", "Baixar WAV"),
]


@app.get("/")
def raiz():
    pagina = DIR_ESTATICO / "index.html"
    if not pagina.is_file():
        return erro("Falta static/index.html do projeto original.", 500)
    html = pagina.read_text("utf-8", "replace")
    for antes, depois in TRADUCOES:
        html = html.replace(antes, depois)
    return Response(html, mimetype="text/html")


@app.get("/static/<path:nome>")
def estatico(nome):
    return send_from_directory(DIR_ESTATICO, nome)


@app.get("/api/estado")
def estado():
    cfg = cargar_config()
    binario = buscar_binario(cfg)
    modelo, mmproj = buscar_modelos(cfg)
    return jsonify({
        "binario": binario,
        "binario_ok": bool(binario and Path(binario).is_file()),
        "version": version_binario(binario),
        "soporta_qwen3tts": soporta(binario),
        "modelo": modelo,
        "modelo_ok": bool(modelo and Path(modelo).is_file()),
        "mmproj": mmproj,
        "mmproj_ok": bool(mmproj and Path(mmproj).is_file()),
        "dispositivos": [],
        "dispositivo_preferido": "",
        "ffmpeg": bool(shutil.which("ffmpeg")),
        "idiomas": IDIOMAS,
        "cpus": os.cpu_count() or 4,
        "config": cfg,
    })


@app.get("/api/config")
def obtener_config():
    return jsonify(cargar_config())


@app.post("/api/config")
def actualizar_config():
    dados = request.get_json(silent=True) or {}
    cfg = cargar_config()
    for chave, valor in dados.items():
        if chave in PADRAO:
            cfg[chave] = valor
    cfg["dispositivo"] = "cpu"
    guardar_config(cfg)
    _cache.clear()
    return jsonify(cfg)


# ---------------- download do modelo ----------------
DESCARGA = {"activa": False, "cancelada": False, "error": "",
            "terminada": False, "archivo": "", "hecho": 0, "total": 0,
            "velocidad": 0.0}


def falta_modelo():
    ggufs = list(DIR_MODELO.glob("*.gguf"))
    return not (any(g.name.lower().startswith("mmproj") for g in ggufs)
                and any(not g.name.lower().startswith("mmproj") for g in ggufs))


@app.get("/api/modelo/catalogo")
def catalogo():
    return jsonify({
        "repo": "Qwen3-TTS GGUF",
        "url": "https://huggingface.co/ggml-org/Qwen3-TTS-12Hz-1.7B-Base-GGUF",
        "catalogo": {
            "modelo": {k: {"etiqueta": v["rotulo"]} for k, v in MODELOS.items()},
            "mmproj": {"compativel": {"etiqueta": "mmproj compativel (vem junto)"}},
        },
        "por_defecto": {"modelo": "0.6b", "mmproj": "compativel"},
        "falta": falta_modelo(),
    })


def bajar_arquivo(repo, nome, total, sha):
    destino = DIR_MODELO / nome
    parcial = DIR_MODELO / (nome + ".parte")
    if destino.is_file() and destino.stat().st_size == total:
        return
    livre = shutil.disk_usage(DIR_MODELO).free
    faltam = total - (parcial.stat().st_size if parcial.exists() else 0)
    if livre < faltam * 1.1:
        raise RuntimeError("Espaco insuficiente para baixar " + nome)
    desde = parcial.stat().st_size if parcial.exists() else 0
    if desde > total:
        parcial.unlink()
        desde = 0
    url = "https://huggingface.co/" + repo + "/resolve/main/" + nome + "?download=true"
    req = urllib.request.Request(url, headers={"User-Agent": "clonar-voz-termux/1.0"})
    if desde:
        req.add_header("Range", "bytes=%d-" % desde)
    try:
        resposta = urllib.request.urlopen(req, timeout=60)
    except urllib.error.HTTPError as exc:
        raise RuntimeError("Hugging Face respondeu HTTP %s" % exc.code) from exc
    if desde and resposta.status != 206:
        desde = 0
        parcial.unlink(missing_ok=True)
    feito, inicio, ultimo = desde, time.time(), 0.0
    DESCARGA.update({"archivo": nome, "hecho": feito, "total": total})
    with resposta, open(parcial, "ab" if desde else "wb") as f:
        while True:
            if DESCARGA["cancelada"]:
                raise RuntimeError("Download cancelado.")
            pedaco = resposta.read(1 << 20)
            if not pedaco:
                break
            f.write(pedaco)
            feito += len(pedaco)
            agora = time.time()
            if agora - ultimo > 0.4 or feito >= total:
                ultimo = agora
                DESCARGA.update({"hecho": feito,
                                 "velocidad": (feito - desde) / max(agora - inicio, 1e-6)})
    if parcial.stat().st_size != total:
        raise RuntimeError(nome + ": tamanho incompleto; baixe de novo para retomar.")
    h = hashlib.sha256()
    with open(parcial, "rb") as f:
        for bloco in iter(lambda: f.read(1 << 22), b""):
            h.update(bloco)
    if h.hexdigest() != sha:
        parcial.unlink(missing_ok=True)
        raise RuntimeError(nome + ": SHA-256 nao confere; arquivo removido.")
    parcial.replace(destino)


@app.post("/api/modelo/descargar")
def descargar():
    if DESCARGA["activa"]:
        return erro("Ja ha um download em andamento.", 409)
    dados = request.get_json(silent=True) or {}
    chave = str(dados.get("modelo") or "0.6b")
    if chave not in MODELOS:
        return erro("Modelo desconhecido.")
    DESCARGA.update({"activa": True, "cancelada": False, "error": "",
                     "terminada": False, "archivo": "", "hecho": 0,
                     "total": 0, "velocidad": 0.0})

    def trabalho():
        try:
            for nome, total, sha in MODELOS[chave]["arquivos"]:
                bajar_arquivo(MODELOS[chave]["repo"], nome, total, sha)
            DESCARGA["terminada"] = True
            _cache.clear()
        except Exception as exc:
            DESCARGA["error"] = str(exc)
        finally:
            DESCARGA["activa"] = False

    threading.Thread(target=trabalho, daemon=True).start()
    return jsonify({"ok": True, "modelo": chave, "mmproj": "compativel"})


@app.post("/api/modelo/cancelar")
def cancelar_descarga():
    DESCARGA["cancelada"] = True
    return jsonify({"ok": True})


@app.get("/api/modelo/progreso")
def progreso_descarga():
    def fluxo():
        while True:
            foto = dict(DESCARGA)
            foto["velocidad"] = round(foto["velocidad"])
            yield "data: " + json.dumps(foto) + "\n\n"
            if not DESCARGA["activa"]:
                return
            time.sleep(0.4)
    return Response(fluxo(), mimetype="text/event-stream",
                    headers={"Cache-Control": "no-cache", "X-Accel-Buffering": "no"})


# ---------------- vozes ----------------
def meta_voz(pasta):
    meta, audio = pasta / "voz.json", pasta / "referencia.wav"
    if not meta.is_file() or not audio.is_file():
        return None
    try:
        dados = json.loads(meta.read_text("utf-8"))
    except (OSError, ValueError):
        return None
    dados["id"] = pasta.name
    dados["duracion"] = round(duracion_wav(audio), 2)
    return dados


@app.get("/api/voces")
def listar_voces():
    vozes = [meta_voz(p) for p in DIR_VOCES.iterdir() if p.is_dir()]
    return jsonify(sorted((v for v in vozes if v),
                          key=lambda v: v.get("creada", ""), reverse=True))


@app.post("/api/voces")
def crear_voz():
    audio = request.files.get("audio")
    nome = (request.form.get("nombre") or "").strip()
    transcricao = (request.form.get("transcripcion") or "").strip()
    if audio is None or not nome:
        return erro("Envie o audio e o nome da voz.")
    pasta = DIR_VOCES / uuid.uuid4().hex[:12]
    pasta.mkdir(parents=True)
    sufixo = Path(audio.filename or "audio.webm").suffix or ".webm"
    bruto = pasta / ("original" + sufixo)
    try:
        audio.save(bruto)
        problema = convertir_a_wav(bruto, pasta / "referencia.wav")
        if problema:
            raise RuntimeError(problema)
    except Exception as exc:
        shutil.rmtree(pasta, ignore_errors=True)
        return erro(str(exc), 500)
    finally:
        bruto.unlink(missing_ok=True)
    (pasta / "voz.json").write_text(json.dumps({
        "nombre": nome, "transcripcion": transcricao,
        "creada": datetime.now().isoformat(timespec="seconds"),
    }, indent=2, ensure_ascii=False), "utf-8")
    return jsonify(meta_voz(pasta) or {})


@app.delete("/api/voces/<id_voz>")
def borrar_voz(id_voz):
    pasta = DIR_VOCES / Path(id_voz).name
    if not pasta.is_dir():
        return erro("Voz nao encontrada.", 404)
    shutil.rmtree(pasta, ignore_errors=True)
    return jsonify({"ok": True})


@app.get("/api/voces/<id_voz>/audio")
def audio_voz(id_voz):
    pasta = DIR_VOCES / Path(id_voz).name
    if not (pasta / "referencia.wav").is_file():
        return erro("Audio nao encontrado.", 404)
    return send_from_directory(pasta, "referencia.wav", mimetype="audio/wav")


# ---------------- geracao ----------------
class Tarea:
    def __init__(self, id_, total, archivo=""):
        self.id = id_
        self.eventos = queue.Queue()
        self.estado = "en_curso"
        self.proceso = None
        self.cancelada = False
        self.total_bloques = total
        self.archivo = archivo
        self.inicio = datetime.now().isoformat(timespec="seconds")
        self.log = DIR_LOGS / ("geracao-" + id_ + ".log")
        self.registrar("inicio", {"bloques": total, "archivo": archivo})

    def registrar(self, tipo, dados):
        linha = "%s %s %s" % (datetime.now().isoformat(timespec="seconds"),
                              tipo, json.dumps(dados, ensure_ascii=False))
        try:
            with open(self.log, "a", encoding="utf-8") as f:
                f.write(linha + "\n")
            with open(DIR_LOGS / "ultima-geracao.log", "a", encoding="utf-8") as f:
                f.write(linha + "\n")
            (DIR_TMP / "ultima-tarefa.json").write_text(json.dumps({
                "id": self.id, "estado": self.estado, "archivo": self.archivo,
                "bloques": self.total_bloques, "inicio": self.inicio,
                "ultimo_evento": tipo, "dados": dados,
                "log": str(self.log),
            }, ensure_ascii=False, indent=2), "utf-8")
        except OSError:
            pass

    def emitir(self, tipo, **dados):
        if tipo in ("fin", "error", "cancelada"):
            self.estado = {"fin": "terminada"}.get(tipo, tipo)
        self.registrar(tipo, dados)
        self.eventos.put({"tipo": tipo, **dados})


TAREAS = {}


def idioma_para_binario(binario, codigo):
    ayuda = ayuda_binario(binario).lower()
    if "portuguese" in ayuda or "english" in ayuda:
        return IDIOMA_NOME.get(codigo, codigo)
    return codigo


def comando(cfg, binario, modelo, mmproj, texto, salida, ref, transcricao):
    hilos = max(1, min(6, int(cfg.get("hilos") or 2)))
    cmd = [binario, "-m", modelo, "-mm", mmproj, "-p", texto,
           "-o", str(salida),
           "--tts-lang", idioma_para_binario(binario, str(cfg["idioma"])),
           "-n", str(int(cfg["max_frames"])),
           "--top-k", str(int(cfg["top_k"])),
           "--top-p", str(float(cfg["top_p"])),
           "--temp", str(float(cfg["temp"])),
           "-ngl", "0", "--device", "none", "--no-mmproj-offload",
           "-t", str(hilos)]
    ayuda = ayuda_binario(binario)
    contexto = max(512, min(2048, int(cfg.get("contexto") or 1024)))
    if "--ctx-size" in ayuda or "-c," in ayuda or " -c " in ayuda:
        cmd += ["-c", str(contexto)]
    if "--threads-batch" in ayuda:
        cmd += ["--threads-batch", str(hilos)]
    if int(cfg.get("semilla", -1)) >= 0:
        cmd += ["-s", str(int(cfg["semilla"]))]
    if ref is not None:
        cmd += ["--tts-speaker-file", str(ref)]
        # Transcricao so com o par 0.6B (mmproj com encoder da referencia);
        # no par 1.7B original ela nao e usada e pode nao ser aceita.
        if (transcricao and "0.6B" in Path(modelo).name
                and "--tts-speaker-text" in ayuda_binario(binario)):
            cmd += ["--tts-speaker-text", transcricao]
    return cmd


def ejecutar_sintesis(tarea, cfg, bloques, ref, transcricao, destino):
    binario = buscar_binario(cfg)
    modelo, mmproj = buscar_modelos(cfg)
    partes = []
    inicio = time.time()
    if not CERROJO.acquire(blocking=False):
        tarea.emitir("log", linea="Outra geracao em andamento; aguardando...")
        CERROJO.acquire()
    try:
        for i, bloque in enumerate(bloques, start=1):
            if tarea.cancelada:
                break
            parcial = DIR_TMP / ("%s_%03d.wav" % (tarea.id, i))
            tarea.emitir("bloque", indice=i, total=len(bloques), texto=bloque)
            tarea.emitir("log", linea="Bloco %d/%d: carregando modelo e gerando "
                                      "(no celular pode levar minutos)..." % (i, len(bloques)))
            try:
                mem = {}
                for linha in Path("/proc/meminfo").read_text("utf-8", "replace").splitlines():
                    campos = linha.split()
                    if len(campos) >= 2 and campos[0] in ("MemTotal:", "MemAvailable:", "SwapTotal:", "SwapFree:"):
                        mem[campos[0][:-1]] = int(campos[1]) // 1024
                tarea.emitir("log", linea="RAM MB: " + json.dumps(mem))
            except OSError:
                pass
            cmd = comando(cfg, binario, modelo, mmproj, bloque, parcial, ref, transcricao)
            tarea.registrar("comando", {"argv": cmd})
            env = dict(os.environ, OMP_NUM_THREADS=str(max(1, min(6, int(cfg.get("hilos") or 2)))))
            tarea.proceso = subprocess.Popen(
                cmd, stdout=subprocess.PIPE, stderr=subprocess.STDOUT,
                text=True, encoding="utf-8", errors="replace", bufsize=1, env=env)
            for linea in tarea.proceso.stdout:
                linea = linea.rstrip()
                if linea:
                    tarea.emitir("log", linea=linea)
            codigo = tarea.proceso.wait()
            tarea.registrar("llama-tts-saiu", {"codigo": codigo, "bloco": i})
            tarea.proceso = None
            if tarea.cancelada:
                break
            if codigo != 0 or not parcial.exists():
                raise RuntimeError(
                    "llama-tts terminou com codigo %s no bloco %d. "
                    "Se foi encerrado sem mensagem, provavelmente faltou RAM." % (codigo, i))
            partes.append(parcial)
        if tarea.cancelada:
            tarea.estado = "cancelada"
            tarea.emitir("cancelada")
            return
        unir_wavs(partes, destino, int(cfg["pausa_ms"]))
        tarea.estado = "terminada"
        tarea.emitir("fin", archivo=destino.name,
                     duracion=round(duracion_wav(destino), 2),
                     segundos=round(time.time() - inicio, 1))
    except Exception as exc:
        tarea.estado = "error"
        tarea.registrar("traceback", {"detalhe": traceback.format_exc()})
        tarea.emitir("error", mensaje=str(exc))
    finally:
        CERROJO.release()
        for p in partes:
            p.unlink(missing_ok=True)


@app.post("/api/generar")
def generar():
    dados = request.get_json(silent=True) or {}
    cfg = cargar_config()
    for chave in ("idioma", "top_k", "top_p", "temp", "semilla", "max_frames",
                  "chars_por_bloque", "pausa_ms", "hilos"):
        if dados.get(chave) not in (None, ""):
            cfg[chave] = dados[chave]
    cfg["dispositivo"] = "cpu"
    cfg["hilos"] = max(1, min(6, int(float(cfg["hilos"] or 2))))
    cfg["contexto"] = max(512, min(2048, int(float(cfg.get("contexto") or 1024))))
    cfg["chars_por_bloque"] = max(80, min(280, int(float(cfg["chars_por_bloque"]))))
    cfg["max_frames"] = max(120, min(720, int(float(cfg["max_frames"]))))
    cfg["temp"] = max(0.1, min(1.2, float(cfg["temp"])))
    if cfg["idioma"] not in IDIOMAS:
        cfg["idioma"] = "pt"
    binario = buscar_binario(cfg)
    modelo, mmproj = buscar_modelos(cfg)
    for rota, rotulo in ((binario, "binario llama-tts"), (modelo, "modelo"),
                         (mmproj, "mmproj")):
        if not rota or not Path(rota).is_file():
            return erro("Nao encontrei o %s. Confira o diagnostico." % rotulo)
    if not soporta(binario):
        return erro("Seu llama.cpp nao aceita Qwen3-TTS (falta --mmproj ou "
                    "--tts-speaker-file no llama-tts). Atualize o llama.cpp.")
    texto = str(dados.get("texto", "")).strip()
    if not texto:
        return erro("Escreva o texto para sintetizar.")
    if len(texto) > 2000:
        return erro("No Termux, limite inicial de 2000 caracteres por geracao.")
    ref, transcricao = None, ""
    if dados.get("voz"):
        pasta = DIR_VOCES / Path(str(dados["voz"])).name
        ref = pasta / "referencia.wav"
        if not ref.is_file():
            return erro("A voz de referencia nao existe.")
        meta = meta_voz(pasta) or {}
        transcricao = str(meta.get("transcripcion") or "")
    bloques = trocear(texto, int(cfg["chars_por_bloque"]))
    id_tarea = uuid.uuid4().hex[:12]
    destino = DIR_SALIDAS / ("%s-%s.wav" % (datetime.now().strftime("%Y%m%d-%H%M%S"), id_tarea))
    tarea = Tarea(id_tarea, len(bloques), destino.name)
    TAREAS[id_tarea] = tarea
    threading.Thread(target=ejecutar_sintesis, daemon=True,
                     args=(tarea, cfg, bloques, ref, transcricao, destino)).start()
    return jsonify({"id": id_tarea, "bloques": len(bloques),
                    "dispositivo": "CPU", "archivo": destino.name})


@app.get("/api/tarea/ultima")
def ultima_tarea():
    arquivo = DIR_TMP / "ultima-tarefa.json"
    if not arquivo.is_file():
        return erro("Nenhuma geracao registrada.", 404)
    try:
        return jsonify(json.loads(arquivo.read_text("utf-8")))
    except (OSError, ValueError):
        return erro("Registro da ultima tarefa ilegivel.", 500)


@app.get("/api/tarea/<id_tarea>/eventos")
def eventos(id_tarea):
    tarea = TAREAS.get(id_tarea)
    if tarea is None:
        # Servidor reiniciou ou navegador perdeu a conexao: devolve o
        # estado persistido em vez de fingir que a tarefa nunca existiu.
        arquivo = DIR_TMP / "ultima-tarefa.json"
        if arquivo.is_file():
            try:
                ultima = json.loads(arquivo.read_text("utf-8"))
            except (OSError, ValueError):
                ultima = {}
            if ultima.get("id") == id_tarea:
                tipo = {"terminada": "fin", "error": "error",
                        "cancelada": "cancelada"}.get(ultima.get("estado"), "error")
                dados = dict(ultima.get("dados") or {})
                if tipo == "error" and "mensaje" not in dados:
                    dados["mensaje"] = ("Servidor reiniciou durante a geracao; "
                                        "veja logs/ultima-geracao.log")
                corpo = "data: " + json.dumps({"tipo": tipo, **dados},
                                              ensure_ascii=False) + "\n\n"
                return Response(corpo, mimetype="text/event-stream",
                                headers={"Cache-Control": "no-cache"})
        return erro("Tarefa nao encontrada.", 404)

    def fluxo():
        while True:
            try:
                evento = tarea.eventos.get(timeout=5)
            except queue.Empty:
                if tarea.estado != "en_curso":
                    return
                yield "data: " + json.dumps({"tipo": "ping"}) + "\n\n"
                continue
            yield "data: " + json.dumps(evento, ensure_ascii=False) + "\n\n"
            if evento["tipo"] in ("fin", "error", "cancelada"):
                return
    return Response(fluxo(), mimetype="text/event-stream",
                    headers={"Cache-Control": "no-cache", "X-Accel-Buffering": "no"})


@app.post("/api/tarea/<id_tarea>/cancelar")
def cancelar(id_tarea):
    tarea = TAREAS.get(id_tarea)
    if tarea is None:
        return erro("Tarefa nao encontrada.", 404)
    tarea.cancelada = True
    if tarea.proceso and tarea.proceso.poll() is None:
        tarea.proceso.kill()
    return jsonify({"ok": True})


@app.get("/api/salidas")
def listar_salidas():
    arquivos = sorted(DIR_SALIDAS.glob("*.wav"),
                      key=lambda p: p.stat().st_mtime, reverse=True)
    return jsonify([{
        "archivo": a.name, "tamano": a.stat().st_size,
        "duracion": round(duracion_wav(a), 2),
        "fecha": datetime.fromtimestamp(a.stat().st_mtime).isoformat(timespec="seconds"),
    } for a in arquivos[:80]])


@app.get("/api/salidas/<archivo>")
def obtener_salida(archivo):
    nome = Path(archivo).name
    if not (DIR_SALIDAS / nome).is_file():
        return erro("Audio nao encontrado.", 404)
    return send_from_directory(DIR_SALIDAS, nome, mimetype="audio/wav",
                               as_attachment=False, download_name=nome)


@app.delete("/api/salidas/<archivo>")
def borrar_salida(archivo):
    (DIR_SALIDAS / Path(archivo).name).unlink(missing_ok=True)
    return jsonify({"ok": True})


def puerto_libre(preferido):
    for puerto in range(preferido, preferido + 20):
        with socket.socket() as s:
            if s.connect_ex(("127.0.0.1", puerto)) != 0:
                return puerto
    return preferido


if __name__ == "__main__":
    puerto = puerto_libre(int(os.environ.get("PUERTO", "8081")))
    if falta_modelo():
        print("\n  [!] Faltam os .gguf em modelo/. Baixe pela interface ou com:")
        print("      python adaptar_clonar_voz_termux.py --baixar-modelo 0.6b")
    print("\n  Clonar-voz (Termux, CPU) -> http://127.0.0.1:%d\n" % puerto)
    app.run(host="127.0.0.1", port=puerto, threaded=True)
