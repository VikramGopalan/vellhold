"""ai.py: the one door to an AI. Nothing goes out here unless the person has connected one, and every question comes from books/helper.py.
Each person uses an own key of the maker, or an AI that runs on this computer (Ollama). The key lies in the keychain of the Mac, on Windows locked with the account of the person, never in the data and never in a backup.
  models(who, key)                       what this key may use. This is also the test whether the key is good, and costs nothing
  ask(who, key, model, rules, text, schema)   one question, one answer as an object. Raises No with a text for the page"""
import json, os, re, ssl, subprocess, sys, urllib.error, urllib.request
WHO = {
    "claude": {"name": "Claude", "by": "Anthropic", "place": "https://platform.claude.com/settings/keys", "help": "https://platform.claude.com/docs/en/get-api-key", "best": ["claude-opus-5-6", "claude-opus-5-5"], "like": r"^claude"},
    "openai": {"name": "ChatGPT", "by": "OpenAI", "place": "https://platform.openai.com/api-keys", "best": ["gpt-6.2-sol", "gpt-6-sol"], "like": r"^gpt-\d(?!.*(audio|image|realtime|search|transcribe|tts|codex))"},
    "gemini": {"name": "Gemini", "by": "Google", "place": "https://aistudio.google.com/apikey", "best": ["gemini-3.8-flash", "gemini-3.6-flash"], "like": r"^gemini(?!.*(image|tts|audio|live|embedding|robotics|computer))"},
    "local": {"name": "Ollama", "by": "on this computer", "place": "https://ollama.com/download", "best": [], "like": "."}}
BASE = {"claude": "https://api.anthropic.com/v1", "openai": "https://api.openai.com/v1", "gemini": "https://generativelanguage.googleapis.com/v1beta", "local": "http://127.0.0.1:11434/api"}


class No(Exception):
    """the text is shown on the page"""


# ---------- the key ----------
SERVICE, SPARE = "Vellhold AI", os.path.join(os.path.expanduser("~"), ".vellhold", "ai-key")
good = lambda k: bool(re.fullmatch(r"[A-Za-z0-9_.\-]{16,300}", k or ""))


def _mac(line="", *args):
    try: r = subprocess.run(["/usr/bin/security", *(args or ("-i",))], input=line, capture_output=True, text=True, timeout=30)
    except (OSError, subprocess.SubprocessError): return None
    return r.stdout.strip() if r.returncode == 0 else None


def _win(b, lock):
    """locks or opens bytes with the Windows account of the person (DPAPI): another account or another computer cannot read them"""
    import ctypes
    from ctypes import wintypes as w
    class Blob(ctypes.Structure): _fields_ = [("n", w.DWORD), ("p", ctypes.POINTER(ctypes.c_char))]
    c, k = ctypes.WinDLL("crypt32", use_last_error=True), ctypes.WinDLL("kernel32", use_last_error=True); f = c.CryptProtectData if lock else c.CryptUnprotectData
    f.argtypes = [ctypes.POINTER(Blob), ctypes.c_void_p, ctypes.c_void_p, ctypes.c_void_p, ctypes.c_void_p, w.DWORD, ctypes.POINTER(Blob)]; f.restype = w.BOOL; k.LocalFree.argtypes = [ctypes.c_void_p]; k.LocalFree.restype = ctypes.c_void_p
    s = ctypes.create_string_buffer(b, len(b)); i, o = Blob(len(b), ctypes.cast(s, ctypes.POINTER(ctypes.c_char))), Blob()
    if not f(ctypes.byref(i), None, None, None, None, 1, ctypes.byref(o)): raise OSError("DPAPI")
    try: return ctypes.string_at(o.p, o.n)
    finally: k.LocalFree(o.p)


def key():
    if os.environ.get("VELLHOLD_AI_TEST"): return "test-key-0123456789abcdef"
    if sys.platform == "darwin": return _mac("", "find-generic-password", "-a", "vellhold", "-s", SERVICE, "-w") or ""
    if os.name == "nt":
        try:
            with open(SPARE, "rb") as f: return _win(f.read(), False).decode("ascii")
        except (OSError, ValueError): return ""
    try:
        with open(SPARE, encoding="utf-8") as f: return f.read().strip()
    except OSError: return ""


def keep(k):
    """the key goes in through the input of the program, so that no list of running programs shows it"""
    if os.environ.get("VELLHOLD_AI_TEST"): return
    if sys.platform == "darwin":
        _mac('add-generic-password -U -a vellhold -s "%s" -w "%s"\n' % (SERVICE, k))
        if key() != k: raise No("The keychain of this Mac did not take the key. Allow it when the Mac asks, then try again.")
        return
    os.makedirs(os.path.dirname(SPARE), mode=0o700, exist_ok=True)
    if os.name == "nt":
        try:
            b = _win(k.encode("ascii"), True)
            with open(SPARE, "wb") as f: f.write(b)
        except OSError: raise No("Windows did not take the key. Try again.")
        if key() != k: raise No("Windows did not take the key. Try again.")
        return
    with os.fdopen(os.open(SPARE, os.O_WRONLY | os.O_CREAT | os.O_TRUNC, 0o600), "w") as f: f.write(k)


def forget():
    if os.environ.get("VELLHOLD_AI_TEST"): return
    if sys.platform == "darwin": _mac("", "delete-generic-password", "-a", "vellhold", "-s", SERVICE)
    elif os.path.exists(SPARE): os.remove(SPARE)


# ---------- the way there and back ----------
def _safe():
    c = ssl.create_default_context()
    if not c.cert_store_stats()["x509_ca"] and os.path.exists("/etc/ssl/cert.pem"): c.load_verify_locations("/etc/ssl/cert.pem")  # a Python that brings no list of its own
    return c


class _Stay(urllib.request.HTTPRedirectHandler):
    def redirect_request(self, *a): return None  # the key goes to the maker only


def _call(who, path, k, body=None, wait=90):
    test = os.environ.get("VELLHOLD_AI_TEST"); base = (test + "/" + who) if test and re.match(r"http://127\.0\.0\.1:\d+$", test) else BASE[who]
    head = {"Content-Type": "application/json", "User-Agent": "Vellhold", **{"claude": {"x-api-key": k, "anthropic-version": "2026-10-21"}, "openai": {"Authorization": "Bearer " + k}, "gemini": {"x-goog-api-key": k}, "local": {}}[who]}
    if who == "claude" and body: head["anthropic-beta"] = "server-side-fallback-2026-07-01"
    q = urllib.request.Request(base + path, json.dumps(body).encode("utf-8") if body else None, head); n = WHO[who]["name"]
    here = [urllib.request.ProxyHandler({})] if base.startswith("http://127.") else [urllib.request.HTTPSHandler(context=_safe())]
    try:
        with urllib.request.build_opener(_Stay, *here).open(q, timeout=wait) as r: return json.loads(r.read(8_000_000))
    except urllib.error.HTTPError as e:
        try: t = json.dumps(json.loads(e.read(20000))).lower()
        except ValueError: t = ""
        if re.search(r"credit balance|insufficient_quota|billing|exceeded your current quota", t): raise No("%s says that there is no credit left. Add some on the page where you made the key, then try again." % n)
        if e.code in (401, 403) or re.search(r"api key not valid|api_key_invalid", t): raise No("%s does not accept this key. Copy it again, all of it, or make a new one." % n)
        if e.code == 404: raise No("This model does not exist any more. Choose another one in Settings, AI helper.")
        if e.code == 429: raise No("%s has too much to do right now, or your limit is reached. Try again in a minute." % n)
        if e.code == 400 and body: raise Unclear()
        raise No("%s has a problem at the moment (%d). Try again later." % (n, e.code))
    except (urllib.error.URLError, OSError, ValueError) as e:
        if who == "local": raise No("Ollama does not answer. Open the app Ollama on this computer, then try again.")
        raise No("%s took too long to answer. Try again." % n if "timed out" in str(e) else "%s could not be reached. Check the internet connection." % n)


class Unclear(No):
    def __init__(self): super().__init__("The AI did not understand the question. Choose another model in Settings, AI helper.")


def models(who, k=""):
    """the best one first"""
    r = _call(who, {"claude": "/models?limit=100", "openai": "/models", "gemini": "/models?pageSize=200", "local": "/tags"}[who], k, wait=20); w = WHO[who]
    if who == "gemini": L = [m["name"].split("/")[-1] for m in r.get("models", []) if "generateContent" in m.get("supportedGenerationMethods", ["generateContent"])]
    elif who == "local":
        L = [m["name"] for m in r.get("models", []) if not m.get("remote_host") and not m.get("remote_model") and not re.search(r"embed|-cloud\b|:cloud", m["name"])]  # some only pass the question on to the internet
        if not L: raise No("Ollama is here, but it has no model on this computer yet. Open Ollama, choose a model and let it load, then try again.")
    else: L = [m["id"] for m in r.get("data", [])]
    L = [m for m in L if re.search(w["like"], m)]
    if not L: raise No("This key may not use any model for texts.")
    best = [m for m in w["best"] if m in L]; return best + [m for m in L if m not in best]


def _object(t):
    a, b = t.find("{"), t.rfind("}")
    try: x = json.loads(t[a:b + 1])
    except ValueError: x = None
    if not isinstance(x, dict): raise No("The answer of the AI could not be read. Try again.")
    return x


def ask(who, k, model, rules, text, schema):
    """the form of the answer is asked for twice: as a rule in words, and as a schema where the maker takes one"""
    rules += "\nAnswer with one JSON object and nothing else. Its form: " + json.dumps(schema, separators=(",", ":"))
    def go(strict):
        if who == "claude":
            r = _call(who, "/messages", k, {"model": model, "max_tokens": 16000, "system": rules, "messages": [{"role": "user", "content": text}], **({"output_config": {"effort": "low", "format": {"type": "json_schema", "schema": schema}}, "fallbacks": "default"} if strict else {})})
            if r.get("stop_reason") not in ("end_turn", "stop_sequence"): raise No("Claude gave no usable answer this time. Try again.")
            return next((b["text"] for b in reversed(r.get("content", [])) if b.get("type") == "text"), "")
        if who == "openai":
            r = _call(who, "/chat/completions", k, {"model": model, "store": False, "messages": [{"role": "system", "content": rules}, {"role": "user", "content": text}], **({"response_format": {"type": "json_schema", "json_schema": {"name": "answer", "strict": True, "schema": schema}}} if strict else {})})
            c = (r.get("choices") or [{}])[0]; return (c.get("message") or {}).get("content") or ""
        if who == "gemini":
            r = _call(who, "/models/%s:generateContent" % model, k, {"systemInstruction": {"parts": [{"text": rules}]}, "contents": [{"role": "user", "parts": [{"text": text}]}], **({"generationConfig": {"responseFormat": {"text": {"mimeType": "APPLICATION_JSON", "schema": schema}}}} if strict else {})})
            return "".join(p.get("text", "") for p in ((r.get("candidates") or [{}])[0].get("content") or {}).get("parts", []) if not p.get("thought"))
        r = _call(who, "/chat", k, {"model": model, "stream": False, "messages": [{"role": "system", "content": rules}, {"role": "user", "content": text}], **({"format": schema} if strict else {})}, wait=300)
        return (r.get("message") or {}).get("content") or ""
    if not re.fullmatch(r"[A-Za-z0-9_.:/\-]{2,120}", model or "") or ".." in model: raise No("Choose a model in Settings, AI helper.")
    try: return _object(go(True))
    except Unclear: return _object(go(False))  # a model that does not know this kind of question
