#!/usr/bin/env python3
"""Vigía del vivo de YouTube.

Corre en el servidor cada 5 minutos (scavengers-vigia.timer). Pregunta a la
API de YouTube si el canal tiene una transmisión al aire. Si YouTube dio por
terminado el vivo (pasa cuando la señal se corta unos segundos), crea uno
nuevo con el título, la descripción y la categoría del último, lo ata a la
clave de transmisión por defecto y avisa al celular por ntfy.

Uso:
  vigia_vivo.py --autorizar   una vez, en una terminal: autoriza la cuenta
  vigia_vivo.py               revisa y, si hace falta, recrea el vivo
  vigia_vivo.py --probar-aviso   manda un aviso de prueba al celular

Archivos (fuera del repo, chmod 600, nunca se imprimen):
  /etc/scavengers/youtube-api.env    GOOGLE_CLIENT_ID, GOOGLE_CLIENT_SECRET,
                                     NTFY_TEMA
  /etc/scavengers/youtube-oauth.json refresh token (lo escribe --autorizar)
"""
import json
import os
import subprocess
import sys
import time
import urllib.error
import urllib.parse
import urllib.request

CONF = "/etc/scavengers/youtube-api.env"
TOKEN = "/etc/scavengers/youtube-oauth.json"
ESTADO = "/var/lib/scavengers-vigia/estado.json"
API = "https://www.googleapis.com/youtube/v3"
ALCANCE = "https://www.googleapis.com/auth/youtube"
# Si recreó hace poco y aún no entra al aire, no recrea otra vez enseguida.
ESPERA_TRAS_CREAR = 15 * 60


def leer_conf():
    conf = {}
    with open(CONF) as f:
        for linea in f:
            linea = linea.strip()
            if linea and not linea.startswith("#") and "=" in linea:
                k, v = linea.split("=", 1)
                conf[k.strip()] = v.strip().strip('"').strip("'")
    for k in ("GOOGLE_CLIENT_ID", "GOOGLE_CLIENT_SECRET"):
        if not conf.get(k):
            sys.exit(f"falta {k} en {CONF}")
    return conf


def pedir(url, datos=None, metodo=None, token=None, cuerpo_json=None):
    cabeceras = {}
    cuerpo = None
    if datos is not None:
        cuerpo = urllib.parse.urlencode(datos).encode()
        cabeceras["Content-Type"] = "application/x-www-form-urlencoded"
    if cuerpo_json is not None:
        cuerpo = json.dumps(cuerpo_json).encode()
        cabeceras["Content-Type"] = "application/json"
    if token:
        cabeceras["Authorization"] = f"Bearer {token}"
    req = urllib.request.Request(url, data=cuerpo, headers=cabeceras, method=metodo)
    try:
        with urllib.request.urlopen(req, timeout=30) as r:
            texto = r.read().decode()
            return json.loads(texto) if texto else {}
    except urllib.error.HTTPError as e:
        detalle = e.read().decode(errors="replace")[:400]
        raise RuntimeError(f"HTTP {e.code} en {url.split('?')[0]}: {detalle}") from None


def guardar_privado(ruta, datos):
    os.makedirs(os.path.dirname(ruta), exist_ok=True)
    tmp = ruta + ".tmp"
    fd = os.open(tmp, os.O_WRONLY | os.O_CREAT | os.O_TRUNC, 0o600)
    with os.fdopen(fd, "w") as f:
        json.dump(datos, f)
    os.replace(tmp, ruta)


def autorizar(conf):
    """Flujo para dispositivos: se aprueba desde el celular o la Mac."""
    r = pedir("https://oauth2.googleapis.com/device/code",
              {"client_id": conf["GOOGLE_CLIENT_ID"], "scope": ALCANCE})
    print("\n1. Abrí en el celular o la Mac:", r["verification_url"])
    print("2. Escribí este código:", r["user_code"])
    print("3. Elegí la cuenta del canal SCAVENGERS y aceptá.\n")
    print("Esperando…", flush=True)
    fin = time.time() + int(r.get("expires_in", 1800))
    pausa = int(r.get("interval", 5))
    while time.time() < fin:
        time.sleep(pausa)
        try:
            t = pedir("https://oauth2.googleapis.com/token", {
                "client_id": conf["GOOGLE_CLIENT_ID"],
                "client_secret": conf["GOOGLE_CLIENT_SECRET"],
                "device_code": r["device_code"],
                "grant_type": "urn:ietf:params:oauth:grant-type:device_code",
            })
        except RuntimeError as e:
            if "authorization_pending" in str(e):
                continue
            if "slow_down" in str(e):
                pausa += 5
                continue
            sys.exit(f"No se pudo autorizar: {e}")
        if "refresh_token" not in t:
            sys.exit("Google no devolvió un refresh token; probá de nuevo.")
        guardar_privado(TOKEN, {"refresh_token": t["refresh_token"]})
        canal = pedir(f"{API}/channels?part=snippet&mine=true", token=t["access_token"])
        nombre = canal.get("items", [{}])[0].get("snippet", {}).get("title", "?")
        print(f"Listo: autorizado para el canal «{nombre}».")
        return
    sys.exit("Se venció el código; corré --autorizar de nuevo.")


def token_de_acceso(conf):
    with open(TOKEN) as f:
        refresh = json.load(f)["refresh_token"]
    t = pedir("https://oauth2.googleapis.com/token", {
        "client_id": conf["GOOGLE_CLIENT_ID"],
        "client_secret": conf["GOOGLE_CLIENT_SECRET"],
        "refresh_token": refresh,
        "grant_type": "refresh_token",
    })
    return t["access_token"]


def avisar(conf, titulo, texto, prioridad="default"):
    tema = conf.get("NTFY_TEMA")
    if not tema:
        return
    req = urllib.request.Request(
        f"https://ntfy.sh/{urllib.parse.quote(tema)}", data=texto.encode(),
        headers={"Title": titulo.encode("utf-8").decode("latin-1"),
                 "Priority": prioridad, "Tags": "tv"})
    try:
        urllib.request.urlopen(req, timeout=20).read()
    except Exception as e:  # el aviso nunca tumba al vigía
        print(f"aviso no enviado: {e}", file=sys.stderr)


def leer_estado():
    try:
        with open(ESTADO) as f:
            return json.load(f)
    except (OSError, ValueError):
        return {}


def senal_activa():
    r = subprocess.run(["systemctl", "is-active", "scavengers-transmision"],
                       capture_output=True, text=True)
    return r.stdout.strip() == "active"


def vivos(token):
    r = pedir(f"{API}/liveBroadcasts?part=id,status&broadcastStatus=active"
              f"&broadcastType=all&maxResults=10", token=token)
    return r.get("items", [])


def ultimo_terminado(token):
    r = pedir(f"{API}/liveBroadcasts?part=id,snippet&broadcastStatus=completed"
              f"&broadcastType=all&maxResults=1", token=token)
    items = r.get("items", [])
    if not items:
        return None
    vid = items[0]["id"]
    v = pedir(f"{API}/videos?part=snippet&id={vid}", token=token).get("items", [])
    return v[0]["snippet"] if v else items[0]["snippet"]


def clave_por_defecto(token):
    r = pedir(f"{API}/liveStreams?part=id,snippet,status&mine=true&maxResults=50",
              token=token)
    items = r.get("items", [])
    for s in items:
        if s["snippet"].get("title", "").lower().startswith("default stream key"):
            return s["id"]
    for s in items:  # si no está con ese nombre, la que esté recibiendo señal
        if s.get("status", {}).get("streamStatus") == "active":
            return s["id"]
    return items[0]["id"] if items else None


def recrear(token, previo):
    titulo = (previo or {}).get("title") or "SCAVENGERS · ecosistema virtual perpetuo 24/7"
    descripcion = (previo or {}).get("description", "")
    b = pedir(f"{API}/liveBroadcasts?part=snippet,status,contentDetails", token=token,
              cuerpo_json={
                  "snippet": {"title": titulo[:100], "description": descripcion[:5000],
                              "scheduledStartTime": time.strftime(
                                  "%Y-%m-%dT%H:%M:%SZ", time.gmtime())},
                  "status": {"privacyStatus": "public",
                             "selfDeclaredMadeForKids": False},
                  "contentDetails": {"enableAutoStart": True, "enableAutoStop": False,
                                     "enableDvr": True, "latencyPreference": "normal",
                                     "monitorStream": {"enableMonitorStream": False}},
              })
    bid = b["id"]
    sid = clave_por_defecto(token)
    if not sid:
        raise RuntimeError("no encontré la clave de transmisión del canal")
    pedir(f"{API}/liveBroadcasts/bind?id={bid}&part=id&streamId={sid}",
          metodo="POST", token=token)
    # Categoría y etiquetas como el vivo anterior (Ciencia y tecnología = 28).
    snip = {"title": titulo[:100], "description": descripcion[:5000],
            "categoryId": (previo or {}).get("categoryId", "28")}
    if (previo or {}).get("tags"):
        snip["tags"] = previo["tags"]
    try:
        pedir(f"{API}/videos?part=snippet", metodo="PUT", token=token,
              cuerpo_json={"id": bid, "snippet": snip})
    except RuntimeError as e:
        print(f"no pude copiar categoría/etiquetas: {e}", file=sys.stderr)
    return bid


def revisar(conf):
    estado = leer_estado()
    ahora = time.time()
    token = token_de_acceso(conf)
    activos = vivos(token)
    al_aire = [b for b in activos if b["status"].get("lifeCycleStatus") == "live"]
    if al_aire:
        if estado.get("caido_desde"):
            avisar(conf, "SCAVENGERS en vivo", "El vivo volvió a estar al aire.")
        guardar_privado(ESTADO, {"vivo": al_aire[0]["id"], "visto": ahora})
        print(f"en vivo {al_aire[0]['id']}")
        return
    caido_desde = estado.get("caido_desde", ahora)
    if activos:
        # Hay uno creado que todavía no entra al aire (p. ej. el que creamos).
        print("hay transmisión creada, esperando que entre al aire:",
              ",".join(b["id"] for b in activos))
        if ahora - estado.get("creado", 0) < ESPERA_TRAS_CREAR:
            guardar_privado(ESTADO, {**estado, "caido_desde": caido_desde})
            return
    if not senal_activa():
        print("el servidor no está mandando señal; no creo un vivo vacío")
        if not estado.get("avisado_sin_senal"):
            avisar(conf, "SCAVENGERS caído",
                   "El servidor no está transmitiendo (scavengers-transmision parado).",
                   "high")
        guardar_privado(ESTADO, {**estado, "caido_desde": caido_desde,
                                 "avisado_sin_senal": True})
        return
    if ahora - estado.get("creado", 0) < ESPERA_TRAS_CREAR:
        print("ya recreé hace poco; espero antes de intentar otra vez")
        return
    previo = ultimo_terminado(token)
    bid = recrear(token, previo)
    print(f"recreado: {bid}")
    avisar(conf, "SCAVENGERS: vivo recreado",
           f"YouTube había cerrado el vivo; puse uno nuevo: https://youtu.be/{bid}")
    guardar_privado(ESTADO, {"caido_desde": caido_desde, "creado": ahora, "nuevo": bid})


def main():
    conf = leer_conf()
    if "--autorizar" in sys.argv:
        autorizar(conf)
    elif "--probar-aviso" in sys.argv:
        avisar(conf, "SCAVENGERS", "Aviso de prueba del vigía del vivo.")
        print("aviso enviado" if conf.get("NTFY_TEMA") else "falta NTFY_TEMA")
    else:
        try:
            revisar(conf)
        except Exception as e:
            print(f"error: {e}", file=sys.stderr)
            est = leer_estado()
            if time.time() - est.get("error_avisado", 0) > 6 * 3600:
                avisar(conf, "SCAVENGERS: falla el vigía", str(e)[:300], "high")
                guardar_privado(ESTADO, {**est, "error_avisado": time.time()})
            sys.exit(1)


if __name__ == "__main__":
    main()
