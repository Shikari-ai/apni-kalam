"""Build-time model fetcher for Apni Kalam. It never fails the build.

Runs inside `docker build` (MODELS_DIR=/models) and on the host to prime the
local ./models cache, so dev builds copy files instead of downloading them:

    python server/fetch_models.py            # host: fills ./models
    python server/fetch_models.py --verify   # check only, exit 1 if anything is missing

What it makes sure exists:
    <MODELS_DIR>/faster-whisper-small/      stock Whisper small (CTranslate2) for speech-to-text
    <MODELS_DIR>/piper/<voice>.onnx(.json)  one Hindi and one English Piper voice
    <MODELS_DIR>/piper/voices.json          which voice speaks which language (read by server/tts.py)
    <MODELS_DIR>/lexicon/hi_IN.dic|.aff     the Hindi word list for fixing one word (server/lexicon.py)

Every file is pinned to a commit of its official Hugging Face repo and checked
by size and SHA-256, so a corrupt or changed download is never used. Any
failure (no internet, bad hash) is printed and skipped: the app still starts,
/api/health reports what is missing, and TTS falls back to espeak-ng.
"""
import hashlib
import json
import os
import shutil
import sys
import time
import urllib.error
import urllib.request
import zipfile
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
MODELS = Path(os.environ.get("MODELS_DIR") or ROOT / "models").resolve()

# ---- Speech-to-text: Systran/faster-whisper-small, pinned commit ----------
WHISPER_NAME = "small"
WHISPER_DIR = MODELS / "faster-whisper-small"
WHISPER_REV = "536b0662742c02347bc0e980a01041f333bce120"
WHISPER_URL = "https://huggingface.co/Systran/faster-whisper-small/resolve/{rev}/{file}"
WHISPER_FILES = {  # file: (size in bytes, sha256)
    "model.bin": (483546902, "3e305921506d8872816023e4c273e75d2419fb89b24da97b4fe7bce14170d671"),
    "config.json": (2370, "b55496ac7940a7ae47d2c01eab40edfd8701feec1229d9cce3b40014383fb828"),
    "tokenizer.json": (2203239, "fb7b63191e9bb045082c79fd742a3106a12c99513ab30df4a0d47fa6cb6fd0ab"),
    "vocabulary.txt": (459861, "34ce3fe1c5041027b3f8d42912270993f986dbc4bb34cf27f951e34a1e453913"),
}

# ---- Speech-to-text for ANSWERS: Whisper large-v3-turbo, int8 CTranslate2 (MIT) ----
# About 3x fewer wrong words than small on our test clips (eval/model_compare.md), so her
# answers use it; replies and commands stay on small (fast). Skipped with ANSWER_MODEL=none.
TURBO_DIR = MODELS / "faster-whisper-turbo-int8"
TURBO_REV = "846f74797293e5f605d509a6ab5395a1f2f2874e"
TURBO_URL = "https://huggingface.co/Zoont/faster-whisper-large-v3-turbo-int8-ct2/resolve/{rev}/{file}"
TURBO_FILES = {
    "config.json": (2487, "27ec8ecb8ba05f3ac81522a7a035bd5ab19a5b567640bf68ccec90ded4fc1726"),
    "model.bin": (814054531, "7482f978f9493b93b3d0bf68a148a1a62ca02547e8ee981358ff8ef2de8a9418"),
    "preprocessor_config.json": (340, "7ccc62c6f2765af1f3b46c00c9b5894426835a05021c8b9c01eecb6dfb542711"),
    "tokenizer.json": (2710337, "297b13372ac43916285644fb9687add3cc62ee2a1adb60da3dc25cc94c1871fd"),
    "vocabulary.json": (1119981, "697ee5a65726e46b4d294d1a243d98e1878f5d81caba17891b1c5ebab7a912a9"),
}

# ---- Hindi specialist for Hindi/Hinglish ANSWERS: vasista22 Whisper large-v2 (Apache-2.0) ----
# Fine-tuned on ~2,400 h of Hindi (GramVaani, ULCA, Shrutilipi, FLEURS train+dev). Hindi exam
# clips: 3.8% word errors vs turbo 9.8%; English answers: unusable (writes Devanagari), so the
# server uses it only for Hindi papers, and only on a GPU. Fetched only for the GPU build
# (GPU=1) unless HINDI_MODEL=1. The conversion ships no tokenizer.json: the server copies
# Whisper small's (same 51865-token multilingual vocabulary) at start-up.
HINDI_DIR = MODELS / "faster-whisper-hindi-large-v2-vasista22"
HINDI_REV = "8f0745b0777b1d78ddc8028068cc0061145b4827"
HINDI_URL = "https://huggingface.co/digikar/vasista22-whisper-hindi-large-v2-ct2-int8/resolve/{rev}/{file}"
HINDI_FILES = {
    "config.json": (11291, "cdf10b12e605059bb2e2f70f1ada20bc033c8e13a1984fc9994e17f14ff1e6a3"),
    "model.bin": (1558764292, "9e5bde48dca2749b907cebe7b278281e42d5b94bc9b896680cf846c527a68b2d"),
    "preprocessor_config.json": (184990, "9b5cd03a36fbb8a627c64d98a5b5b126ead95a77720723944487311f0110b666"),
    "vocabulary.json": (1068103, "3f5e68832e43da76309a6999c4335648cd67bb8781b158867f422a674b7cbd78"),
}

# ---- Text-to-speech: rhasspy/piper-voices, pinned commit (2026-11-28) -----
PIPER_DIR = MODELS / "piper"
PIPER_REV = "613b6e5ad36ddca4e70e171957291483dc244d9f"
PIPER_URL = "https://huggingface.co/rhasspy/piper-voices/resolve/{rev}/{path}"
# name: repo folder, (onnx size, sha256), (json size, sha256), notes for credits.
# Defaults were picked by synthesising the app's lines and transcribing them back
# with Whisper (lower error = clearer): pratham beat priyamvada and rohan on Hindi;
# hfc_male said every English word right and matches pratham (male). The
# Indian-accented en_US-l2arctic speakers misread prompts ("Delete the last line"),
# so no Indian English voice is used. The others stay here so a voice can be
# swapped by ear: docker compose build --build-arg HI_VOICE=hi_IN-priyamvada-medium
VOICES = {
    "hi_IN-pratham-medium": {
        "lang": "hi", "dir": "hi/hi_IN/pratham/medium", "gender": "male", "license": "CC BY-NC-SA 4.0",
        "onnx": (63516050, "169964b0871667f6793416d4b35e97357a68ba1ad01df8580c28048989ee7693"),
        "json": (4970, "b68edd2cd7950dd436314013b7cd12e9699e5a3f6fe5af5af94294cf6aa7b9fd"),
    },
    "hi_IN-priyamvada-medium": {
        "lang": "hi", "dir": "hi/hi_IN/priyamvada/medium", "gender": "female", "license": "CC BY-NC-SA 4.0",
        "onnx": (63516050, "aa63bcf2cd493b55a450f280e23cf77f03afc9af7015e6e5acd43b652f166c88"),
        "json": (4973, "5efc0ccf7529f3528996d46e0fac1f969f681d44a8e55bfa6236ff8841b5d52d"),
    },
    "hi_IN-rohan-medium": {
        "lang": "hi", "dir": "hi/hi_IN/rohan/medium", "gender": "male", "license": "IIT Madras IndicTTS licence",
        "onnx": (62950044, "b65dc80fb34d9dcd1cf684cb297966a34983bbc93bb1696fe207f32b0b33a091"),
        "json": (5041, "07b9ae19bd0bac7fbbc99f7ee69c91245eb5470e926632c31fc0c50ba653c817"),
    },
    "en_US-hfc_male-medium": {
        "lang": "en", "dir": "en/en_US/hfc_male/medium", "gender": "male", "license": "CC BY-NC-SA 4.0",
        "onnx": (63201294, "d11e403a02bdf5a670c877b3dc56e0e1c8cece6fb30289586314dffdc0a78cb0"),
        "json": (5033, "f66847424aed0bf99ecbb5d7cfde47c0a906f426a0daf7c46f305e7d21afd886"),
    },
    "en_US-lessac-medium": {
        "lang": "en", "dir": "en/en_US/lessac/medium", "gender": "female", "license": "Blizzard 2013 Lessac licence",
        "onnx": (63201294, "5efe09e69902187827af646e1a6e9d269dee769f9877d17b16b1b46eeaaf019f"),
        "json": (4885, "efe19c417bed055f2d69908248c6ba650fa135bc868b0e6abb3da181dab690a0"),
    },
}
DEFAULT_VOICES = {"hi": "hi_IN-pratham-medium", "en": "en_US-hfc_male-medium"}

RETRIES = 3
USER_AGENT = "apni-kalam-fetch/0.1"
_no_network = False   # set after a download fails for want of a network, so later ones skip fast


def log(msg):
    print(f"fetch_models: {msg}", flush=True)


def sha256_of(path):
    h = hashlib.sha256()
    with open(path, "rb") as f:
        for block in iter(lambda: f.read(1 << 20), b""):
            h.update(block)
    return h.hexdigest()


def file_ok(path, size, sha):
    """True when the file exists with the pinned size and SHA-256."""
    path = Path(path)
    return path.is_file() and path.stat().st_size == size and sha256_of(path) == sha


def download(url, dest, size, sha):
    """Stream url to dest (via a .part file), keep it only if size and SHA-256 match."""
    global _no_network
    dest = Path(dest)
    if _no_network:
        log(f"  {dest.name}: skipped (no internet)")
        return False
    dest.parent.mkdir(parents=True, exist_ok=True)
    part = dest.with_name(dest.name + ".part")
    network_errors = 0
    for attempt in range(1, RETRIES + 1):
        try:
            t0, h, got = time.time(), hashlib.sha256(), 0
            req = urllib.request.Request(url, headers={"User-Agent": USER_AGENT})
            with urllib.request.urlopen(req, timeout=60) as r, open(part, "wb") as out:
                for block in iter(lambda: r.read(1 << 20), b""):
                    out.write(block)
                    h.update(block)
                    got += len(block)
            if got != size or h.hexdigest() != sha:
                raise ValueError(f"checksum mismatch (got {got} bytes, sha256 {h.hexdigest()[:12]}...)")
            os.replace(part, dest)
            secs = max(time.time() - t0, 0.01)
            log(f"  downloaded {dest.name}: {got / 1e6:.1f} MB in {secs:.0f} s")
            return True
        except Exception as e:  # network, disk or checksum problem: retry, then give up
            log(f"  {dest.name}: attempt {attempt}/{RETRIES} failed: {e}")
            part.unlink(missing_ok=True)
            # DNS / connection failures (not HTTP errors) mean there is no network at all
            if isinstance(e, (urllib.error.URLError, TimeoutError, ConnectionError)) \
                    and not isinstance(e, urllib.error.HTTPError):
                network_errors += 1
            if attempt < RETRIES:
                time.sleep(2 * attempt)
    if network_errors == RETRIES:
        _no_network = True
        log("  no internet: skipping the remaining downloads")
    return False


# ---------------------------------------------------------------- whisper --
def whisper_missing():
    return [f for f, (size, sha) in WHISPER_FILES.items() if not file_ok(WHISPER_DIR / f, size, sha)]


def ensure_whisper(allow_download=True):
    missing = whisper_missing()
    if not missing:
        log(f"ASR: {WHISPER_DIR} ok (verified)")
        return True
    log(f"ASR: missing or bad in {WHISPER_DIR}: {', '.join(missing)}")
    if not allow_download:
        return False
    # 1) the official faster-whisper downloader, pinned to the same commit
    try:
        from faster_whisper import download_model
        log("ASR: downloading Whisper small with faster_whisper.download_model ...")
        download_model(WHISPER_NAME, output_dir=str(WHISPER_DIR), revision=WHISPER_REV)
        shutil.rmtree(WHISPER_DIR / ".cache", ignore_errors=True)  # hub metadata, not needed
    except Exception as e:
        log(f"ASR: download_model failed: {e}")
    # 2) plain HTTPS for anything still missing or wrong
    for f in whisper_missing():
        size, sha = WHISPER_FILES[f]
        download(WHISPER_URL.format(rev=WHISPER_REV, file=f), WHISPER_DIR / f, size, sha)
    missing = whisper_missing()
    if missing:
        log(f"ASR: STILL MISSING {', '.join(missing)}; the app will report asr not ready")
        return False
    log("ASR: ok (downloaded, verified)")
    return True


def ensure_turbo(allow_download=True):
    """The answer model. Optional: without it answers use small (the app still works)."""
    if os.environ.get("ANSWER_MODEL", "").strip().lower() == "none":
        log("ASR (answers): skipped (ANSWER_MODEL=none)")
        return True
    missing = [f for f, (size, sha) in TURBO_FILES.items() if not file_ok(TURBO_DIR / f, size, sha)]
    if not missing:
        log(f"ASR (answers): {TURBO_DIR} ok (verified)")
        return True
    if not allow_download:
        return False
    for f in missing:
        size, sha = TURBO_FILES[f]
        download(TURBO_URL.format(rev=TURBO_REV, file=f), TURBO_DIR / f, size, sha)
    missing = [f for f, (size, sha) in TURBO_FILES.items() if not file_ok(TURBO_DIR / f, size, sha)]
    if missing:
        log(f"ASR (answers): missing {', '.join(missing)}; answers will use Whisper small")
        return False
    log("ASR (answers): ok (downloaded, verified)")
    return True


def ensure_hindi(allow_download=True):
    """The Hindi specialist. Only for the GPU build (it is too slow on a CPU to be used there)."""
    wanted = os.environ.get("GPU", "0") == "1" or os.environ.get("HINDI_MODEL", "") == "1"
    missing = [f for f, (size, sha) in HINDI_FILES.items() if not file_ok(HINDI_DIR / f, size, sha)]
    if not missing:
        log(f"ASR (Hindi): {HINDI_DIR} ok (verified)")
        return True
    if not wanted:
        log("ASR (Hindi): the Whisper Hindi model is not needed for the CPU build (Hindi answers use Koyal)")
        return "skipped"
    if not allow_download:
        return False
    for f in missing:
        size, sha = HINDI_FILES[f]
        download(HINDI_URL.format(rev=HINDI_REV, file=f), HINDI_DIR / f, size, sha)
    missing = [f for f, (size, sha) in HINDI_FILES.items() if not file_ok(HINDI_DIR / f, size, sha)]
    if missing:
        log(f"ASR (Hindi): missing {', '.join(missing)}; Hindi answers will use turbo")
        return False
    log("ASR (Hindi): ok (downloaded, verified)")
    return True


# ------------------------------------------------------------------ piper --
def ensure_voice(name, allow_download=True):
    """Make sure one Piper voice is present and verified. Returns its voices.json entry or None."""
    v = VOICES[name]
    files = {"onnx": PIPER_DIR / f"{name}.onnx", "json": PIPER_DIR / f"{name}.onnx.json"}
    for kind, path in files.items():
        size, sha = v[kind]
        if file_ok(path, size, sha):
            continue
        if not allow_download:
            log(f"TTS: {path.name} missing or bad")
            return None
        url = PIPER_URL.format(rev=PIPER_REV, path=f"{v['dir']}/{path.name}")
        log(f"TTS: downloading {path.name} ...")
        if not download(url, path, size, sha):
            return None
    try:
        config = json.loads(files["json"].read_text(encoding="utf-8"))
    except Exception as e:
        log(f"TTS: cannot read {files['json'].name}: {e}")
        return None
    log(f"TTS: {name} ok (verified)")
    return {
        "name": name,
        "model": str(files["onnx"]),        # absolute path where this script ran
        "config": str(files["json"]),
        "model_file": files["onnx"].name,   # same files, relative to voices.json's folder
        "config_file": files["json"].name,
        "speaker": None,                    # single-speaker voices
        "sample_rate": config.get("audio", {}).get("sample_rate", 22050),
        "espeak_voice": config.get("espeak", {}).get("voice"),
        "gender": v["gender"],
        "license": v["license"],
        "source": f"https://huggingface.co/rhasspy/piper-voices/tree/{PIPER_REV}/{v['dir']}",
    }


def chosen_voice(lang):
    """Default voice for a language, or the HI_VOICE / EN_VOICE override if it is a known voice."""
    wanted = (os.environ.get(f"{lang.upper()}_VOICE") or "").strip()
    if wanted and wanted in VOICES and VOICES[wanted]["lang"] == lang:
        return wanted
    if wanted:
        log(f"TTS: ignoring {lang.upper()}_VOICE={wanted!r} (not a known {lang} voice)")
    return DEFAULT_VOICES[lang]


def ensure_piper(allow_download=True):
    PIPER_DIR.mkdir(parents=True, exist_ok=True)
    table = {}
    for lang in ("hi", "en"):
        try:
            table[lang] = ensure_voice(chosen_voice(lang), allow_download)
        except Exception as e:
            log(f"TTS: {lang} voice failed: {e}")
            table[lang] = None
    if allow_download:  # --verify never writes
        tmp = PIPER_DIR / "voices.json.tmp"
        tmp.write_text(json.dumps(table, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
        os.replace(tmp, PIPER_DIR / "voices.json")
        log(f"TTS: wrote {PIPER_DIR / 'voices.json'}")
    return all(table.values())


# ---- Hindi word list for "fix one word" (server/lexicon.py): the Hindi Hunspell dictionary ----
# LibreOffice dictionaries (GPL; originally the janabhaaratii / Aspell Hindi list), pinned commit.
# Optional: without it, a correction can only use the word the ear heard.
LEXICON_DIR = MODELS / "lexicon"
LEXICON_REV = "2bb5f4cd04b2a0a3cba85ce9879c99ace1b10221"
LEXICON_URL = "https://raw.githubusercontent.com/LibreOffice/dictionaries/{rev}/hi_IN/{file}"
LEXICON_FILES = {
    "hi_IN.dic": (5004835, "1e01f962a02638ef73e3f8de3c44bfd854f7059d31c9fa96cff0b73a2840f9d9"),
    "hi_IN.aff": (12671, "3ab96772dc3d1cdbec4141798efb8b7a091b92c9acbeb5dfd3c4998a5c508302"),
}


def ensure_lexicon(allow_download=True):
    LEXICON_DIR.mkdir(parents=True, exist_ok=True)
    ok = True
    for name, (size, sha) in LEXICON_FILES.items():
        dest = LEXICON_DIR / name
        if file_ok(dest, size, sha):
            continue
        if not allow_download:
            ok = False
            continue
        try:
            if not download(LEXICON_URL.format(rev=LEXICON_REV, file=name), dest, size, sha):
                ok = False
        except Exception as e:
            log(f"lexicon: {name} failed: {e}")
            ok = False
    return ok


# ---- Koyal Hindi 120M on ONNX: the Hindi answer ear (server/koyal_sherpa.py) ----------------
# Made by tools/export_koyal_onnx.py from adalat-ai/koyal-hi-120m-1.0 (CC-BY-4.0; a gated repo, so
# a build cannot fetch the original). Hosted, with credit, as a zip on Cloudflare R2 (KOYAL_ZIP_URL),
# or as single files wherever KOYAL_ONNX_REPO points (tools/upload_koyal_onnx.py); every file is
# checked against the SHA-256 below, whoever hosts it. Without the files Hindi answers use the
# Whisper path (server/asr.py).
KOYAL_DIR = MODELS / "koyal-hi-120m-onnx"
# The zip is in two parts (Wrangler uploads at most 315 MB a file). KOYAL_ZIP_URL is the folder that
# holds them; the default is the bucket's public link (switched on 4 Dec 2026).
KOYAL_ZIP_URL = "https://pub-c82082b1636d46398b2d970b920f9dae.r2.dev/koyal-hi-120m-onnx/"
KOYAL_ZIP = ("koyal-hi-120m-onnx.zip", 566356436, "be6afacd4fe8a0f73bd3848f5d132c813544918b67119d4260c6dc227693e648")
KOYAL_ZIP_PARTS = {
    "koyal-hi-120m-onnx.zip.001": (293601280, "5c5f0c033839293474a8da2cebe2738e340760ae16e4a2bb076a7f7bdba4aa83"),
    "koyal-hi-120m-onnx.zip.002": (272755156, "0abdb6956476a103985e039b333baddd1068c453af3ae579c7b13a690eb99a6a"),
}
KOYAL_ZIP_FOLDER = "koyal-hi-120m-onnx/"   # the files sit in this folder inside the zip
KOYAL_URL = "https://huggingface.co/{repo}/resolve/{rev}/{file}"
KOYAL_FILES = {  # file: (size in bytes, sha256); the int8 set runs on any CPU, fp32 on an NVIDIA GPU
    "tokens.txt": (6038, "2b079c26dfcb4e9246f9703f1f16aff11b1abd2950d28ca1d9af5a1cd79d6e54"),
    "encoder.int8.onnx": (137421310, "1cd942108028f6aceaa9ca7094a2243faa3fd99f9657997663dd8cbec8419d07"),
    "decoder.int8.onnx": (3628184, "b66e622b81480a43a5ddea3ecdd1a2337154342efee216dfcc0d18de91cb4fa2"),
    "joiner.int8.onnx": (1081672, "3430efd0c87f38d80e35675f3eb5345c8ebfda7f9a71dd10712fac371d189909"),
}
KOYAL_GPU_FILES = {
    "encoder.onnx": (481422225, "140d6fb76b795d99c1bfa5f0a4ba1efcfa6eeed8ad6757444ae30b3a97ae0246"),
    "decoder.onnx": (14442365, "21c11d2512a8f35d82123e4050a0623de4cc4100c3486b0a02129393b2d1a495"),
    "joiner.onnx": (4284085, "4ab54149f1273215ecf824b47d1df264f5d071c5c8a4face637978ce3773ee08"),
    "cuda.config": (64, "2043d002306e39d529bf0bedb8b1d112c4bb7d6f0458bdbcc4eaf962f550c989"),
}


def ensure_koyal(allow_download=True):
    files = dict(KOYAL_FILES, **(KOYAL_GPU_FILES if os.environ.get("GPU", "0") == "1" else {}))
    missing = [n for n, (size, sha) in files.items() if not file_ok(KOYAL_DIR / n, size, sha)]
    if not missing:
        return True
    zip_url = os.environ.get("KOYAL_ZIP_URL", "").strip() or KOYAL_ZIP_URL
    repo = os.environ.get("KOYAL_ONNX_REPO", "").strip()
    if not zip_url and not repo:
        log(f"koyal: {len(missing)} file(s) not here and no KOYAL_ZIP_URL: Hindi answers use Whisper")
        return "not hosted yet (Hindi answers use Whisper)"
    if not allow_download:
        log(f"koyal: {len(missing)} file(s) missing: {', '.join(missing)}")
        return False
    KOYAL_DIR.mkdir(parents=True, exist_ok=True)
    if zip_url and koyal_from_zip(zip_url, {n: files[n] for n in missing}):
        return True
    if not repo:
        return False
    rev = os.environ.get("KOYAL_ONNX_REV", "main").strip() or "main"
    ok = True
    for name in missing:
        size, sha = files[name]
        try:
            if not download(KOYAL_URL.format(repo=repo, rev=rev, file=name), KOYAL_DIR / name, size, sha):
                ok = False
        except Exception as e:
            log(f"koyal: {name} failed: {e}")
            ok = False
    return ok


def koyal_from_zip(base, want):
    """Download Koyal's zip parts from the folder URL base, join them, check the zip's SHA-256 and
    unpack the files in want ({name: (size, sha256)}) into KOYAL_DIR, each checked against its pin.
    The parts and the zip are deleted afterwards (also inside `docker build`, so the image stays small).
    A CPU build unpacks only the int8 files but still downloads the whole zip (566 MB)."""
    base = base.rstrip("/") + "/"
    work = MODELS / ".koyal-zip"
    name, size, sha = KOYAL_ZIP
    try:
        work.mkdir(parents=True, exist_ok=True)
        log(f"koyal: downloading the zip ({size / 1e6:.0f} MB in {len(KOYAL_ZIP_PARTS)} parts) from {base}")
        for part, (psize, psha) in KOYAL_ZIP_PARTS.items():
            if not download(base + part, work / part, psize, psha):
                return False
        with open(work / name, "wb") as out:      # join, dropping each part as it is copied
            for part in KOYAL_ZIP_PARTS:
                with open(work / part, "rb") as f:
                    shutil.copyfileobj(f, out, 1 << 20)
                (work / part).unlink()
        if not file_ok(work / name, size, sha):
            log("koyal: the joined zip does not match its SHA-256")
            return False
        ok = True
        with zipfile.ZipFile(work / name) as z:
            for f, (fsize, fsha) in want.items():
                tmp = KOYAL_DIR / (f + ".part")
                with z.open(KOYAL_ZIP_FOLDER + f) as src, open(tmp, "wb") as out:
                    shutil.copyfileobj(src, out, 1 << 20)
                if file_ok(tmp, fsize, fsha):
                    os.replace(tmp, KOYAL_DIR / f)
                    log(f"  unpacked {f}: {fsize / 1e6:.1f} MB")
                else:
                    tmp.unlink(missing_ok=True)
                    log(f"  {f}: does not match its SHA-256, not used")
                    ok = False
        return ok
    except Exception as e:  # disk full, bad zip, ...: Hindi answers use Whisper
        log(f"koyal: the zip failed: {e}")
        return False
    finally:
        shutil.rmtree(work, ignore_errors=True)


def main():
    verify_only = "--verify" in sys.argv[1:]
    log(f"models dir {MODELS}" + (" (verify only)" if verify_only else ""))
    results = {}
    for label, step in (("asr", ensure_whisper), ("asr_answers", ensure_turbo), ("asr_hindi", ensure_hindi),
                        ("koyal", ensure_koyal), ("tts", ensure_piper), ("lexicon", ensure_lexicon)):
        try:
            results[label] = step(allow_download=not verify_only)
        except Exception as e:  # never let one step stop the other, or the build
            log(f"{label}: unexpected error: {e}")
            results[label] = False
    word = lambda ok: ("skipped (CPU build)" if ok == "skipped" else ok if isinstance(ok, str)
                       else "ready" if ok else "MISSING")
    log("summary: " + ", ".join(f"{k} {word(ok)}" for k, ok in results.items()))
    return 1 if verify_only and not all(results.values()) else 0


if __name__ == "__main__":
    try:
        code = main()
    except Exception as e:
        log(f"unexpected error, continuing without models: {e}")
        code = 0
    sys.exit(code)
