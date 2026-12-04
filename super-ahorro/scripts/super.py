#!/usr/bin/env python3
"""super-ahorro: compara una boleta de supermercado peruana contra los catálogos online.

Solo biblioteca estándar de Python 3.9+. Subcomandos:

  validar     boleta.json                      -> revisa que las líneas sumen el total
  buscar      --tienda T --q "texto" | --ean N -> candidatos de una tienda
  candidatos  boleta.json --out DIR            -> candidatos por producto y tienda
  cotizar     DIR [--ubigeo 150122]            -> totales, ahorro, RESULTADOS.md, reporte.html
  carrito     DIR --tienda T                   -> enlace de carrito + verificación en sesión limpia
  redactar    foto.jpg salida.jpg --cajas ...  -> tapa datos personales de la foto (requiere Pillow)

Nada de esto paga ni confirma pedidos. El script nunca inicia sesión en ninguna tienda.
"""
import argparse
import datetime as dt
import html
import http.cookiejar
import json
import os
import re
import sys
import time
import unicodedata
import urllib.error
import urllib.parse
import urllib.request

UA = "super-ahorro-peru/1.0 (skill de comparacion de precios para uso personal)"
PAUSA = 0.5  # segundos entre pedidos a un mismo sitio: uso personal, sin martillar
LIMA = dt.timezone(dt.timedelta(hours=-5))

TIENDAS = {
    "wong": {"nombre": "Wong", "host": "www.wong.pe", "tipo": "vtex"},
    "metro": {"nombre": "Metro", "host": "www.metro.pe", "tipo": "vtex"},
    "plazavea": {"nombre": "Plaza Vea", "host": "www.plazavea.com.pe", "tipo": "vtex"},
    "tottus": {"nombre": "Tottus", "host": "www.tottus.com.pe", "tipo": "tottus"},
    "vivanda": {"nombre": "Vivanda", "host": "www.vivanda.com.pe", "tipo": "vivanda"},
}
# Qué se comprobó sobre el carrito de cada tienda (ver references/plataformas.md).
CARRITO = {
    "metro": "enlace",      # /checkout/cart/add funciona sin sesión (verificado)
    "plazavea": "enlace",   # ídem
    "wong": "login",        # el sitio exige iniciar sesión antes de agregar
    "vivanda": "login",     # el sitio exige correo antes de agregar
    "tottus": "navegador",  # carrito anónimo, pero atado a la sesión del navegador
}
CLASES = ("exacta", "equivalente", "alternativa", "no_disponible")
CUENTAN = ("exacta", "equivalente")  # las alternativas solo cuentan si el usuario las autorizó


# ---------------------------------------------------------------- utilidades
def ahora():
    return dt.datetime.now(LIMA).strftime("%Y-%m-%d %H:%M (hora de Lima)")


def die(msg, code=1):
    print(f"ERROR: {msg}", file=sys.stderr)
    sys.exit(code)


def pedir(url, data=None, opener=None, intentos=3):
    """GET/POST con reintentos. Devuelve (status, texto). No sigue ante 401/403: no se evaden bloqueos."""
    headers = {"User-Agent": UA, "Accept": "application/json, text/html;q=0.9", "Accept-Language": "es-PE"}
    body = None
    if data is not None:
        body = json.dumps(data).encode()
        headers["Content-Type"] = "application/json"
    ultimo = None
    for i in range(intentos):
        try:
            req = urllib.request.Request(url, data=body, headers=headers)
            abrir = opener.open if opener else urllib.request.urlopen
            with abrir(req, timeout=40) as r:
                time.sleep(PAUSA)
                return r.status, r.read().decode("utf-8", "replace")
        except urllib.error.HTTPError as e:
            if e.code in (401, 403, 429):
                raise RuntimeError(
                    f"{urllib.parse.urlsplit(url).netloc} respondió {e.code} (bloqueo o límite). "
                    "No se reintenta ni se evade; usar el navegador del usuario o esperar."
                )
            ultimo = f"HTTP {e.code}"
            if e.code == 404:
                break
        except Exception as e:  # red caída, timeout, DNS
            ultimo = f"{type(e).__name__}: {e}"
        time.sleep(1.5 * (i + 1))
    raise RuntimeError(f"No se pudo leer {url} ({ultimo})")


def norm(s):
    s = unicodedata.normalize("NFKD", str(s or "")).encode("ascii", "ignore").decode().lower()
    return re.sub(r"[^a-z0-9.,]+", " ", s).strip()


STOP = set("de del la el los las con sin en y a x por para un una und unid".split())
UNIDADES = {"kg": ("g", 1000), "k": ("g", 1000), "kilo": ("g", 1000), "g": ("g", 1), "gr": ("g", 1), "grs": ("g", 1),
            "l": ("ml", 1000), "lt": ("ml", 1000), "lts": ("ml", 1000), "litro": ("ml", 1000), "litros": ("ml", 1000),
            "ml": ("ml", 1), "cc": ("ml", 1)}


def medida(texto):
    """Extrae (cantidad_en_base, base) -> ('g'|'ml') y unidades por paquete. None si no se identifica."""
    t = norm(texto)
    m = re.search(r"(\d+(?:[.,]\d+)?)\s*(kg|kilo|k|grs|gr|g|litros|litro|lts|lt|l|ml|cc)\b", t)
    med = None
    if m:
        base, mult = UNIDADES[m.group(2)]
        med = (round(float(m.group(1).replace(",", ".")) * mult, 2), base)
    p = re.search(r"(?:\bx\s*(\d{1,3})\b(?!\s*(?:kg|g|gr|ml|l|lt)\b))|(?:(\d{1,3})\s*(?:un|und|unid|unidades|pack)\b)|"
                  r"(?:(?:pack|paquete|sixpack|six pack)\s*x?\s*(\d{1,3})\b)", t)
    pack = None
    if p:
        pack = int(next(g for g in p.groups() if g))
    elif "sixpack" in t or "six pack" in t:
        pack = 6
    return med, pack


def puntaje(consulta, marca, nombre_cand, marca_cand):
    """Heurística 0-100 solo para ORDENAR candidatos. La clasificación la decide Claude leyendo los nombres."""
    q = [w for w in norm(consulta).split() if w not in STOP and not re.fullmatch(r"[\d.,]+\w*", w)]
    c = norm(nombre_cand + " " + (marca_cand or ""))
    pts = 50 * (sum(1 for w in q if w in c) / len(q)) if q else 0
    if marca and norm(marca) and norm(marca) in c:
        pts += 20
    mq, pq = medida(consulta)
    mc, pc = medida(nombre_cand)
    if mq and mc:
        if mq[1] == mc[1] and abs(mq[0] - mc[0]) <= 0.02 * mq[0]:
            pts += 25
        else:
            pts -= 20
    if " + " in nombre_cand or norm(nombre_cand).startswith("pack "):
        pts -= 25  # combos con otro producto: casi nunca son lo que dice la boleta
    if (pq or 1) != (pc or 1):
        pts -= 15
    else:
        pts += 5
    return max(0, min(100, round(pts)))


# ---------------------------------------------------------------- tiendas
def _vtex_norm(tienda, p):
    host = TIENDAS[tienda]["host"]
    out = []
    for it in p.get("items", [])[:3]:
        sellers = it.get("sellers") or []
        s = next((x for x in sellers if x.get("sellerDefault")), sellers[0] if sellers else None)
        if not s:
            continue
        co = s.get("commertialOffer", {})
        promos = []
        for t in (co.get("Teasers") or []) + (co.get("PromotionTeasers") or []):
            n = t.get("<Name>k__BackingField") or t.get("Name")
            if n and n not in promos:
                promos.append(n)
        precio = co.get("Price") or None
        out.append({
            "tienda": tienda, "sku": str(it.get("itemId")), "vendedor": str(s.get("sellerId")),
            "nombre": it.get("nameComplete") or p.get("productName"), "marca": p.get("brand"),
            "ean": it.get("ean") or None, "ref": p.get("productReference"),
            "url": f"https://{host}/{p.get('linkText')}/p",
            "precio": precio, "precio_lista": co.get("ListPrice") or None,
            "promos_condicionadas": promos,  # p. ej. descuento con tarjeta de la tienda: NO incluido en "precio"
            "disponible": bool(co.get("IsAvailable")) and bool(precio),
            "stock": co.get("AvailableQuantity"),
            "unidad": it.get("measurementUnit") or "un", "multiplicador": it.get("unitMultiplier") or 1,
        })
    return out


def buscar_vtex(tienda, q=None, ean=None, n=8):
    host = TIENDAS[tienda]["host"]
    if ean:
        qs = "fq=" + urllib.parse.quote(f"alternateIds_Ean:{ean}")
    else:
        qs = "ft=" + urllib.parse.quote(q)
    url = f"https://{host}/api/catalog_system/pub/products/search?{qs}&_from=0&_to={n - 1}"
    _, txt = pedir(url)
    try:
        data = json.loads(txt)
    except ValueError:
        data = []
    if not isinstance(data, list):
        return [], url
    res = []
    for p in data:
        res.extend(_vtex_norm(tienda, p)[:1])
    return res, url


def buscar_tottus(q, n=8):
    url = "https://www.tottus.com.pe/tottus-pe/buscar?Ntt=" + urllib.parse.quote_plus(q)
    _, txt = pedir(url)
    m = re.search(r'<script id="__NEXT_DATA__"[^>]*>(.*?)</script>', txt, re.S)
    if not m:
        return [], url
    pp = json.loads(m.group(1)).get("props", {}).get("pageProps", {})
    res = []
    for r in (pp.get("results") or [])[:n]:
        precios = {}
        for p in r.get("prices", []):
            try:
                precios[p["type"]] = float(p["price"][0].replace(",", ""))
            except (KeyError, IndexError, ValueError):
                pass
        base = precios.get("internetPrice") or precios.get("normalPrice")
        promos = []
        if "cmrPrice" in precios:
            promos.append(f"Precio con tarjeta CMR: S/ {precios['cmrPrice']:.2f}")
        meas = r.get("measurements") or {}
        res.append({
            "tienda": "tottus", "sku": str(r.get("skuId")), "vendedor": r.get("sellerId"),
            "nombre": r.get("displayName"), "marca": r.get("brand"), "ean": None, "ref": str(r.get("productId")),
            "url": r.get("url"), "precio": base, "precio_lista": precios.get("normalPrice") or base,
            "promos_condicionadas": promos, "disponible": base is not None, "stock": None,
            "unidad": (meas.get("unit") or "un").lower(), "multiplicador": 1,
            "formato": meas.get("format"), "vendido_por": r.get("sellerName"),
        })
    return res, url


def _flight(txt):
    """Une los fragmentos de datos que Next.js incrusta en la página (self.__next_f.push)."""
    partes = []
    for m in re.finditer(r'self\.__next_f\.push\(\[1,("(?:[^"\\]|\\.)*")\]\)', txt):
        try:
            partes.append(json.loads(m.group(1)))
        except ValueError:
            pass
    return "".join(partes)


def buscar_vivanda(q, n=8):
    url = "https://www.vivanda.com.pe/search/" + urllib.parse.quote(q)
    _, txt = pedir(url)
    res = []
    fl = _flight(txt)
    i = fl.find('"initialProducts":')
    if i >= 0:
        try:
            obj, _ = json.JSONDecoder().raw_decode(fl[i + len('"initialProducts":'):])
            for p in (obj.get("products") or [])[:n]:
                sku = (p.get("skus") or [{}])[0]
                seller = sku.get("seller") or {}
                precios = {x.get("type"): x.get("value") for x in seller.get("prices") or []}
                regular = precios.get("REGULAR")
                general = precios.get("PROMOTIONAL_GENERAL") or regular
                promos = [f"{k}: S/ {v:.2f}" for k, v in precios.items()
                          if k not in ("REGULAR", "PROMOTIONAL_GENERAL") and isinstance(v, (int, float))]
                slug = p.get("permalink") or p.get("slug")
                res.append({
                    "tienda": "vivanda", "sku": str(sku.get("skuId") or p.get("sku")), "vendedor": seller.get("sellerId"),
                    "nombre": p.get("name"), "marca": (p.get("brand") or {}).get("name"),
                    "ean": sku.get("ean") or None, "ref": p.get("productRefId") or sku.get("skuRefId"),
                    "url": f"https://www.vivanda.com.pe/{slug}/p" if slug else None,
                    "precio": general, "precio_lista": regular or general, "promos_condicionadas": promos,
                    "disponible": (seller.get("availableUnits") or 0) > 0 and general is not None,
                    "stock": seller.get("availableUnits"), "unidad": "un", "multiplicador": 1,
                })
        except ValueError:
            res = []
    # Respaldo y fuente de la URL: el bloque JSON-LD que la propia página publica.
    ld = {}
    for m in re.finditer(r'<script type="application/ld\+json"[^>]*>(.*?)</script>', txt, re.S):
        try:
            d = json.loads(m.group(1))
        except ValueError:
            continue
        if isinstance(d, dict) and d.get("@type") == "ItemList":
            for e in d.get("itemListElement", []):
                it = e.get("item", {})
                ld[str(it.get("sku"))] = it
    if res:
        for r in res:
            if not r["url"] and r["sku"] in ld:
                r["url"] = ld[r["sku"]].get("url")
    else:
        for sku, it in list(ld.items())[:n]:
            of = it.get("offers", {})
            try:
                precio = float(of.get("price"))
            except (TypeError, ValueError):
                precio = None
            res.append({"tienda": "vivanda", "sku": sku, "vendedor": "vivanda", "nombre": it.get("name"),
                        "marca": (it.get("brand") or {}).get("name"), "ean": None, "ref": None, "url": it.get("url"),
                        "precio": precio, "precio_lista": precio, "promos_condicionadas": [],
                        "disponible": "InStock" in str(of.get("availability")), "stock": None,
                        "unidad": "un", "multiplicador": 1})
    return res, url


def buscar(tienda, q=None, ean=None, n=8):
    tipo = TIENDAS[tienda]["tipo"]
    if tipo == "vtex":
        return buscar_vtex(tienda, q=q, ean=ean, n=n)
    if ean:
        return [], None  # Tottus y Vivanda no exponen búsqueda por código de barras
    return (buscar_tottus if tipo == "tottus" else buscar_vivanda)(q, n=n)


def consultas(item):
    """De la más específica a la más general. Se detiene en la primera que devuelve algo."""
    cands = [item.get("busqueda"),
             " ".join(str(x) for x in (item.get("producto"), item.get("marca"), item.get("presentacion")) if x),
             " ".join(str(x) for x in (item.get("producto"), item.get("marca")) if x)]
    vistos, out = set(), []
    for c in cands:
        c = re.sub(r"\s+", " ", c or "").strip()
        if c and c.lower() not in vistos:
            vistos.add(c.lower())
            out.append(c)
    return out


# ---------------------------------------------------------------- comandos
def cargar(path):
    try:
        with open(path, encoding="utf-8") as f:
            return json.load(f)
    except FileNotFoundError:
        die(f"No existe {path}")
    except ValueError as e:
        die(f"{path} no es JSON válido: {e}")


def guardar(path, obj):
    with open(path, "w", encoding="utf-8") as f:
        json.dump(obj, f, ensure_ascii=False, indent=2)


def validar_boleta(b):
    """Devuelve (ok, lista de mensajes). Tolerancias: 0.02 por línea; 0.05 en el total (redondeo a favor)."""
    msgs, ok = [], True
    for campo in ("supermercado", "fecha", "total_boleta", "items"):
        if b.get(campo) in (None, "", []):
            ok = False
            msgs.append(f"Falta el campo '{campo}'.")
    if not ok:
        return False, msgs
    suma = 0.0
    for it in b["items"]:
        n = it.get("n")
        for campo in ("descripcion_boleta", "cantidad", "total"):
            if it.get(campo) in (None, ""):
                ok = False
                msgs.append(f"Línea {n}: falta '{campo}'.")
        if it.get("total") is None:
            continue
        suma += float(it["total"])
        if it.get("precio_unitario") is not None and it.get("cantidad") is not None:
            esperado = float(it["cantidad"]) * float(it["precio_unitario"]) - float(it.get("descuento") or 0)
            if abs(esperado - float(it["total"])) > 0.02:
                ok = False
                msgs.append(f"Línea {n} ({it.get('descripcion_boleta')}): cantidad × precio − descuento = "
                            f"{esperado:.2f}, pero el total de la línea dice {float(it['total']):.2f}.")
    neto = suma - float(b.get("descuentos_globales") or 0) + float(b.get("otros_cargos") or 0)
    dif = round(neto - float(b["total_boleta"]), 2)
    redondeo = float(b.get("redondeo") or 0)
    if abs(dif + redondeo) > 0.05 and abs(dif) > 0.05:
        ok = False
        msgs.append(f"Las líneas suman {neto:.2f} y la boleta dice {float(b['total_boleta']):.2f} "
                    f"(diferencia {dif:+.2f}). Falta o sobra alguna línea, o hay un descuento sin registrar.")
    else:
        msgs.append(f"Suma de líneas {neto:.2f} = total de la boleta {float(b['total_boleta']):.2f} "
                    f"(diferencia {dif:+.2f}).")
    if b.get("no_legible"):
        msgs.append(f"Hay {len(b['no_legible'])} línea(s) no legibles: la comparación no cubre toda la boleta.")
    return ok, msgs


def cmd_validar(a):
    ok, msgs = validar_boleta(cargar(a.boleta))
    print(("OK  " if ok else "NO CUADRA  ") + "\n    ".join(msgs))
    sys.exit(0 if ok else 2)


def cmd_buscar(a):
    res, url = buscar(a.tienda, q=a.q, ean=a.ean, n=a.n)
    for r in res:
        r["puntaje"] = puntaje(a.q or "", None, r["nombre"] or "", r["marca"])
    print(json.dumps({"consultado": ahora(), "fuente": url, "resultados": res}, ensure_ascii=False, indent=2))


def cmd_candidatos(a):
    b = cargar(a.boleta)
    ok, msgs = validar_boleta(b)
    if not ok and not a.forzar:
        die("La boleta no cuadra; corrige la extracción antes de comparar (o usa --forzar):\n  " + "\n  ".join(msgs), 2)
    os.makedirs(a.out, exist_ok=True)
    tiendas = [t.strip() for t in a.tiendas.split(",") if t.strip()]
    for t in tiendas:
        if t not in TIENDAS:
            die(f"Tienda desconocida: {t}. Opciones: {', '.join(TIENDAS)}")
    out = {"consultado": ahora(), "tiendas": tiendas, "items": {}, "errores": []}
    caidas = set()
    for it in b["items"]:
        n = str(it["n"])
        out["items"][n] = {}
        for t in tiendas:
            reg = {"consulta": None, "fuente": None, "candidatos": []}
            if t in caidas:
                reg["error"] = "tienda no accesible en esta corrida"
                out["items"][n][t] = reg
                continue
            try:
                vistos = {}
                if it.get("ean"):
                    res, url = buscar(t, ean=it["ean"], n=3)
                    for r in res:
                        r["por_ean"] = True
                        vistos[r["sku"]] = r
                    if res:
                        reg["consulta"], reg["fuente"] = f"EAN {it['ean']}", url
                for q in consultas(it):
                    if len(vistos) >= 3:
                        break
                    res, url = buscar(t, q=q, n=a.n)
                    if res and not reg["consulta"]:
                        reg["consulta"], reg["fuente"] = q, url
                    for r in res:
                        vistos.setdefault(r["sku"], r)
                ref = " ".join(str(x) for x in (it.get("producto"), it.get("marca"), it.get("presentacion")) if x)
                for r in vistos.values():
                    r["puntaje"] = 100 if r.get("por_ean") else puntaje(ref, it.get("marca"), r["nombre"] or "", r["marca"])
                reg["candidatos"] = sorted(vistos.values(), key=lambda r: -r["puntaje"])[: a.n]
            except RuntimeError as e:
                reg["error"] = str(e)
                out["errores"].append(f"{t}: {e}")
                if "bloqueo" in str(e) or "No se pudo leer" in str(e):
                    caidas.add(t)
            out["items"][n][t] = reg
            print(f"  [{n}] {it.get('descripcion_boleta')!s:.38} · {t}: {len(reg['candidatos'])} candidato(s)", file=sys.stderr)
    guardar(os.path.join(a.out, "boleta.json"), b)
    guardar(os.path.join(a.out, "candidatos.json"), out)
    # Tabla legible para decidir las coincidencias
    L = [f"# Candidatos · consultado {out['consultado']}", ""]
    for it in b["items"]:
        n = str(it["n"])
        L.append(f"## [{n}] {it.get('descripcion_boleta')} — {it.get('producto') or '?'} · {it.get('marca') or 'marca ?'} · "
                 f"{it.get('presentacion') or 'presentación ?'} · cant {it.get('cantidad')} · pagó S/ {float(it['total']):.2f}")
        for t in tiendas:
            reg = out["items"][n][t]
            if reg.get("error"):
                L.append(f"- **{t}**: ERROR {reg['error']}")
                continue
            if not reg["candidatos"]:
                L.append(f"- **{t}**: sin resultados")
                continue
            for c in reg["candidatos"][:5]:
                precio = f"S/ {c['precio']:.2f}" if c.get("precio") else "sin precio"
                extra = ("" if c["disponible"] else " · SIN STOCK") + (" · mismo EAN" if c.get("por_ean") else "")
                if c.get("unidad") not in (None, "un"):
                    extra += f" · por {c['unidad']} (mult. {c['multiplicador']})"
                L.append(f"- **{t}** `{c['sku']}` {c['nombre']} · {c.get('marca') or ''} · {precio}{extra} · ean {c.get('ean') or '-'} · p{c['puntaje']}")
        L.append("")
    with open(os.path.join(a.out, "candidatos.md"), "w", encoding="utf-8") as f:
        f.write("\n".join(L))
    print(f"Listo: {a.out}/candidatos.md y candidatos.json. Errores: {len(out['errores'])}")
    if caidas:
        print("Tiendas no accesibles: " + ", ".join(sorted(caidas)))


def simular_vtex(tienda, lineas, ubigeo):
    """Simulación oficial de carrito (sin sesión): precio real, stock y costo de envío para un ubigeo."""
    host = TIENDAS[tienda]["host"]
    body = {"items": [{"id": l["sku"], "quantity": l["cant_carrito"], "seller": l.get("vendedor") or "1"} for l in lineas],
            "country": "PER"}
    if ubigeo:
        body["postalCode"] = ubigeo
    _, txt = pedir(f"https://{host}/api/checkout/pub/orderForms/simulation?sc=1", data=body)
    d = json.loads(txt)
    items = {str(i.get("id")): i for i in d.get("items") or []}
    # El costo de cada modalidad viene repartido por producto: se suma por modalidad.
    suma, cubre = {}, {}
    # Solo cuentan los productos que la tienda sí puede entregar; los rechazados no traen modalidades.
    info = [li for li in (d.get("logisticsInfo") or []) if li.get("slas")]
    for li in info:
        for s in li.get("slas") or []:
            k = (s.get("deliveryChannel"), s.get("name") or s.get("id"))
            suma[k] = suma.get(k, 0) + (s.get("price") or 0) / 100
            cubre[k] = cubre.get(k, 0) + 1
    envios = [(k[0], k[1], round(v, 2)) for k, v in suma.items() if cubre[k] == len(info)]
    return items, envios, [m.get("text") for m in d.get("messages") or []]


def cmd_cotizar(a):
    d = a.dir
    b = cargar(os.path.join(d, "boleta.json"))
    cand = cargar(os.path.join(d, "candidatos.json"))
    sel = cargar(os.path.join(d, "seleccion.json"))
    ubigeo = a.ubigeo or sel.get("ubigeo")
    tiendas = cand["tiendas"]
    items = {str(i["n"]): i for i in b["items"]}
    filas, avisos = {}, []
    try:
        dias = (dt.datetime.now(LIMA).date() - dt.date.fromisoformat(str(b["fecha"]))).days
    except ValueError:
        dias = None
    if dias is not None and dias > 30:
        avisos.append(
            f"La boleta tiene {dias} días. Lo pagado es de esa fecha y los precios de las tiendas son de hoy: "
            "la diferencia mezcla el cambio de tienda con el cambio de precios en el tiempo. "
            "La comparación entre tiendas (todas a precios de hoy) sí es directa."
        )
    porT = {t: [] for t in tiendas}
    for n, it in items.items():
        filas[n] = {}
        for t in tiendas:
            s = (sel.get("items", {}).get(n) or {}).get(t) or {"clase": "no_disponible"}
            clase = s.get("clase")
            if clase not in CLASES:
                die(f"seleccion.json: clase inválida en ítem {n}/{t}: {clase!r}. Usa {CLASES}.")
            fila = {"clase": clase, "nota": s.get("nota"), "autorizado": bool(s.get("autorizado"))}
            if clase != "no_disponible":
                c = next((x for x in cand["items"].get(n, {}).get(t, {}).get("candidatos", []) if x["sku"] == str(s.get("sku"))), None)
                if c is None:
                    die(f"seleccion.json: el sku {s.get('sku')} de {n}/{t} no está en candidatos.json. "
                        "Solo se pueden elegir productos realmente encontrados (usa 'buscar' y vuelve a correr 'candidatos').")
                if not c.get("precio"):
                    fila.update(clase="no_disponible", nota="encontrado pero sin precio publicado")
                else:
                    cant = float(s.get("cantidad_tienda") or it["cantidad"])
                    mult = float(c.get("multiplicador") or 1)
                    fila.update({k: c.get(k) for k in ("sku", "vendedor", "nombre", "marca", "url", "precio", "precio_lista",
                                                         "promos_condicionadas", "disponible", "unidad", "ean")})
                    fila["cantidad"] = cant
                    fila["cant_carrito"] = max(1, round(cant / mult))
                    fila["total"] = round(c["precio"] * cant, 2)
                    fila["fuente"] = cand["items"][n][t].get("fuente")
                    if not c.get("disponible"):
                        fila["clase_original"], fila["clase"] = clase, "no_disponible"
                        fila["nota"] = "sin stock online al consultar"
                    porT[t].append(fila)
            filas[n][t] = fila
    # Confirmación con la simulación de carrito donde es anónima (Metro, Plaza Vea)
    envio = {}
    for t in tiendas:
        if CARRITO.get(t) != "enlace" or not porT[t] or a.sin_simulacion:
            continue
        try:
            sims, envs, msgs = simular_vtex(t, porT[t], ubigeo)
            for f in porT[t]:
                s = sims.get(f["sku"])
                if not s or s.get("availability") != "available" or not s.get("sellingPrice"):
                    f["clase_original"], f["clase"] = f["clase"], "no_disponible"
                    f["nota"] = f"el carrito lo rechaza para el ubigeo {ubigeo or 'sin ubicación'}: {(s or {}).get('availability', 'no encontrado')}"
                    continue
                real = round(s["sellingPrice"] / 100 * f["cant_carrito"], 2)
                if abs(real - f["total"]) > 0.02 and f.get("unidad") == "un":
                    avisos.append(f"{t} · {f['nombre']}: catálogo S/ {f['total']:.2f}, carrito S/ {real:.2f}. Se usa el del carrito.")
                    f["total"], f["precio"] = real, round(real / f["cantidad"], 2)
                f["verificado_en_carrito"] = True
            deliv = sorted(p for ch, _, p in envs if ch == "delivery")
            pick = sorted(p for ch, _, p in envs if ch == "pickup-in-point")
            envio[t] = {"ubigeo": ubigeo, "delivery_desde": deliv[0] if deliv else None,
                        "recojo_desde": pick[0] if pick else None}
        except (RuntimeError, ValueError) as e:
            avisos.append(f"{t}: no se pudo simular el carrito ({e}); se usan precios de catálogo.")
    # Totales
    def cuenta(f):
        return f["clase"] in CUENTAN or (f["clase"] == "alternativa" and f["autorizado"])

    N = len(items)
    total_lineas = round(sum(float(i["total"]) for i in items.values()), 2)
    res = {}
    for t in tiendas:
        enc = [n for n in items if cuenta(filas[n][t])]
        tot = round(sum(filas[n][t]["total"] for n in enc), 2)
        orig = round(sum(float(items[n]["total"]) for n in enc), 2)
        res[t] = {"nombre": TIENDAS[t]["nombre"], "encontrados": len(enc), "de": N, "cobertura": round(len(enc) / N, 4) if N else 0,
                  "exactas": sum(1 for n in enc if filas[n][t]["clase"] == "exacta"),
                  "total_tienda": tot, "original_mismos_items": orig, "ahorro": round(orig - tot, 2),
                  "ahorro_pct": round(100 * (orig - tot) / orig, 2) if orig else None,
                  "envio": envio.get(t), "carrito": CARRITO.get(t)}
    elegibles = [t for t in tiendas if res[t]["cobertura"] >= a.cobertura_min]
    comun = [n for n in items if all(cuenta(filas[n][t]) for t in elegibles)] if elegibles else []
    cesta = None
    if elegibles and comun:
        orig = round(sum(float(items[n]["total"]) for n in comun), 2)
        tots = {t: round(sum(filas[n][t]["total"] for n in comun), 2) for t in elegibles}
        orden = sorted(tots, key=tots.get)
        g = orden[0]
        cesta = {"items": comun, "n_items": len(comun), "de": N, "original": orig, "totales": tots,
                 "ganador": g, "ganador_nombre": TIENDAS[g]["nombre"], "total_ganador": tots[g],
                 "ahorro": round(orig - tots[g], 2), "ahorro_pct": round(100 * (orig - tots[g]) / orig, 2) if orig else None,
                 "empate": len(orden) > 1 and abs(tots[orden[1]] - tots[g]) < 0.005,
                 "origen_gana": tots[g] >= orig}
    comp = {"consultado": cand["consultado"], "cotizado": ahora(), "ubigeo": ubigeo,
            "origen": {"supermercado": b["supermercado"], "fecha": b["fecha"], "total_boleta": float(b["total_boleta"]),
                       "suma_lineas": total_lineas},
            "cobertura_minima": a.cobertura_min, "tiendas": res, "elegibles": elegibles,
            "excluidas": [t for t in tiendas if t not in elegibles], "cesta_comparable": cesta,
            "filas": filas, "avisos": avisos, "errores_busqueda": cand.get("errores", [])}
    guardar(os.path.join(d, "comparacion.json"), comp)
    escribir_resultados(d, b, comp)
    escribir_reporte(d, b, comp)
    print(f"Listo: {d}/RESULTADOS.md, reporte.html, comparacion.json")
    if cesta:
        if cesta["origen_gana"]:
            print(f"Cesta comparable ({cesta['n_items']}/{N}): ninguna tienda mejora lo pagado (S/ {cesta['original']:.2f}).")
        else:
            print(f"Cesta comparable ({cesta['n_items']}/{N} productos): gana {cesta['ganador_nombre']} "
                  f"S/ {cesta['total_ganador']:.2f} vs S/ {cesta['original']:.2f} pagados "
                  f"→ ahorro S/ {cesta['ahorro']:.2f} ({cesta['ahorro_pct']:.1f} %).")
    else:
        print("No hay cesta comparable: ninguna tienda alcanza la cobertura mínima. No se declara ganador.")


ETIQ = {"exacta": "Exacta", "equivalente": "Equivalente", "alternativa": "Alternativa", "no_disponible": "No disponible"}


def soles(x):
    return "—" if x is None else f"S/ {x:,.2f}"


def escribir_resultados(d, b, comp):
    T = list(comp["tiendas"])
    L = [f"# Resultados · boleta de {b['supermercado']} del {b['fecha']}", "",
         f"- Precios consultados: {comp['consultado']}. Cotizado: {comp['cotizado']}.",
         f"- Ubicación usada para stock y envío: ubigeo {comp['ubigeo'] or 'no indicado'}.",
         f"- Total de la boleta: **{soles(comp['origen']['total_boleta'])}** ({len(b['items'])} productos; suma de líneas {soles(comp['origen']['suma_lineas'])}).",
         "- Los precios son los publicados online ese momento; el precio en tienda física puede ser distinto.",
         "- Descuentos que exigen tarjeta de la tienda NO están incluidos en los totales.", ""]
    c = comp["cesta_comparable"]
    L.append("## Veredicto")
    if not c:
        L.append(f"Ninguna tienda encontró al menos el {comp['cobertura_minima']:.0%} de los productos. **No se declara ganador.**")
    elif c["origen_gana"]:
        L.append(f"En la cesta comparable ({c['n_items']} de {c['de']} productos) **ninguna tienda online mejora lo que pagaste** "
                 f"({soles(c['original'])}). La más cercana: {c['ganador_nombre']} con {soles(c['total_ganador'])}.")
    else:
        L.append(f"Cesta comparable: **{c['n_items']} de {c['de']} productos**, los que están en todas las tiendas con cobertura suficiente "
                 f"({', '.join(comp['tiendas'][t]['nombre'] for t in comp['elegibles'])}).")
        L.append("")
        L.append(f"- Pagaste por esos productos: **{soles(c['original'])}**")
        L.append(f"- Más barato: **{c['ganador_nombre']}**, {soles(c['total_ganador'])}" + (" (empate con otra tienda)" if c["empate"] else ""))
        L.append(f"- Ahorro: **{soles(c['ahorro'])}** ({c['ahorro_pct']:.2f} %)")
    if comp["excluidas"]:
        L.append("- Fuera del veredicto por baja cobertura: " + ", ".join(
            f"{comp['tiendas'][t]['nombre']} ({comp['tiendas'][t]['encontrados']}/{comp['tiendas'][t]['de']})" for t in comp["excluidas"]))
    L += ["", "## Totales por tienda", "",
          "| Tienda | Encontrados | Exactas | Total en tienda | Pagaste por esos mismos | Ahorro | % | Envío (delivery desde) | Carrito |",
          "|---|---|---|---|---|---|---|---|---|"]
    car = {"enlace": "enlace directo", "login": "requiere iniciar sesión", "navegador": "solo en el navegador del usuario"}
    for t in T:
        r = comp["tiendas"][t]
        env = soles(r["envio"]["delivery_desde"]) if r.get("envio") and r["envio"]["delivery_desde"] is not None else "no verificado"
        pct = f"{r['ahorro_pct']:.2f} %" if r["ahorro_pct"] is not None else "—"
        L.append(f"| {r['nombre']} | {r['encontrados']}/{r['de']} ({r['cobertura']:.0%}) | {r['exactas']} | {soles(r['total_tienda'])} | "
                 f"{soles(r['original_mismos_items'])} | {soles(r['ahorro'])} | {pct} | {env} | {car.get(r['carrito'], '—')} |")
    L += ["", "El ahorro de cada fila compara solo los productos que esa tienda sí tiene; no sirve para comparar tiendas entre sí. "
              "Para eso está la cesta comparable del veredicto.", "", "## Producto por producto", ""]
    L.append("| # | En la boleta | Cant. | Pagaste | " + " | ".join(comp["tiendas"][t]["nombre"] for t in T) + " |")
    L.append("|---|---|---|---|" + "---|" * len(T))
    for it in b["items"]:
        n = str(it["n"])
        celdas = []
        for t in T:
            f = comp["filas"][n][t]
            if f["clase"] == "no_disponible":
                celdas.append("No disponible" + (f" ({f['nota']})" if f.get("nota") else ""))
            else:
                marca = "" if f["clase"] != "alternativa" or f["autorizado"] else " · no sumada"
                celdas.append(f"[{soles(f['total'])}]({f['url']}) · {ETIQ[f['clase']]}{marca}")
        desc = " ".join(str(x) for x in (it.get("producto"), it.get("marca"), it.get("presentacion")) if x) or it["descripcion_boleta"]
        L.append(f"| {n} | {desc} | {it['cantidad']} | {soles(float(it['total']))} | " + " | ".join(celdas) + " |")
    L += ["", "## Productos elegidos y fuentes", ""]
    for it in b["items"]:
        n = str(it["n"])
        L.append(f"**[{n}] {it['descripcion_boleta']}**")
        for t in T:
            f = comp["filas"][n][t]
            if f.get("sku") and f["clase"] != "no_disponible":
                promo = (" · promo condicionada: " + "; ".join(f["promos_condicionadas"])) if f.get("promos_condicionadas") else ""
                L.append(f"- {comp['tiendas'][t]['nombre']}: {f['nombre']} · {soles(f['precio'])} × {f['cantidad']:g} · {ETIQ[f['clase']]}"
                         f"{' · ' + f['nota'] if f.get('nota') else ''}{promo} · {f['url']}")
        L.append("")
    if comp["avisos"] or comp["errores_busqueda"]:
        L += ["## Avisos", ""] + [f"- {x}" for x in comp["avisos"] + comp["errores_busqueda"]] + [""]
    with open(os.path.join(d, "RESULTADOS.md"), "w", encoding="utf-8") as f:
        f.write("\n".join(L))


def escribir_reporte(d, b, comp):
    here = os.path.dirname(os.path.abspath(__file__))
    with open(os.path.join(here, "..", "assets", "reporte.html"), encoding="utf-8") as f:
        tpl = f.read()
    carritos = {}
    for t in TIENDAS:
        f = os.path.join(d, f"carrito-{t}.json")
        if os.path.exists(f) and t in comp["tiendas"]:
            carritos[t] = cargar(f)
    datos = {"boleta": {"supermercado": b["supermercado"], "fecha": b["fecha"],
                        "items": [{k: i.get(k) for k in ("n", "descripcion_boleta", "producto", "marca", "presentacion", "cantidad", "total")}
                                  for i in b["items"]]},
             "comp": comp,
        "carritos": carritos,
    }
    out = tpl.replace("/*__DATOS__*/null", json.dumps(datos, ensure_ascii=False).replace("</", "<\\/"))
    with open(os.path.join(d, "reporte.html"), "w", encoding="utf-8") as f:
        f.write(out)


def cmd_carrito(a):
    d = a.dir
    comp = cargar(os.path.join(d, "comparacion.json"))
    t = a.tienda
    if t not in comp["tiendas"]:
        die(f"{t} no está en la comparación.")
    lineas = []
    for n, por in comp["filas"].items():
        f = por[t]
        if f["clase"] in CUENTAN or (f["clase"] == "alternativa" and f["autorizado"]):
            lineas.append(f)
    if not lineas:
        die("No hay productos seleccionados para esa tienda.")
    modo = CARRITO.get(t)
    out = {"tienda": t, "generado": ahora(), "modo": modo, "productos": [
        {"sku": f["sku"], "nombre": f["nombre"], "cantidad": f["cant_carrito"], "url": f["url"]} for f in lineas]}
    if TIENDAS[t]["tipo"] != "vtex":
        out["tipo_entrega"] = "lista_de_enlaces"
        out["nota"] = ("Esta tienda no ofrece enlace de carrito. Lo de abajo es una LISTA de productos, no un carrito. "
                       "Para armar el carrito hay que hacerlo en el navegador del usuario (ver SKILL.md, paso 6).")
        guardar(os.path.join(d, f"carrito-{t}.json"), out)
        escribir_reporte(d, cargar(os.path.join(d, "boleta.json")), comp)
        print(json.dumps(out, ensure_ascii=False, indent=2))
        return
    host = TIENDAS[t]["host"]
    qs = "&".join(f"sku={urllib.parse.quote(f['sku'])}&qty={f['cant_carrito']}&seller={urllib.parse.quote(f.get('vendedor') or '1')}" for f in lineas)
    link = f"https://{host}/checkout/cart/add?{qs}&sc=1"
    out["enlace"] = link
    if modo != "enlace":
        out["tipo_entrega"] = "enlace_no_verificado"
        out["nota"] = ("Esta tienda exige iniciar sesión para agregar productos, así que el enlace no se puede verificar desde aquí; "
                       "pedir al usuario que lo abra y confirme qué productos cargó.")
        guardar(os.path.join(d, f"carrito-{t}.json"), out)
        escribir_reporte(d, cargar(os.path.join(d, "boleta.json")), comp)
        print(json.dumps(out, ensure_ascii=False, indent=2))
        return
    # Verificación: abrir el enlace en una sesión nueva (sin cookies) y leer el carrito que resulta.
    jar = http.cookiejar.CookieJar()
    opener = urllib.request.build_opener(urllib.request.HTTPCookieProcessor(jar))
    pedir(link, opener=opener)
    _, txt = pedir(f"https://{host}/api/checkout/pub/orderForm", opener=opener)
    of = json.loads(txt)
    real = {str(i["id"]): i for i in of.get("items") or []}
    dif = []
    for f in lineas:
        r = real.get(f["sku"])
        if not r:
            dif.append(f"falta {f['nombre']}")
        elif r.get("quantity") != f["cant_carrito"]:
            dif.append(f"{f['nombre']}: cantidad {r.get('quantity')} en vez de {f['cant_carrito']}")
        elif r.get("availability") != "available":
            dif.append(f"{f['nombre']}: {r.get('availability')}")
    extra = [i.get("name") for k, i in real.items() if k not in {f["sku"] for f in lineas}]
    if extra:
        dif.append("sobran: " + ", ".join(extra))
    out["tipo_entrega"] = "carrito_funcional" if not dif else "carrito_con_diferencias"
    out["verificacion"] = {"metodo": "enlace abierto en sesión nueva sin cookies; contenido leído del carrito resultante",
                           "items_en_carrito": len(real), "items_esperados": len(lineas), "diferencias": dif,
                           "subtotal_carrito": (of.get("value") or 0) / 100,
                           "mensajes": [m.get("text") for m in of.get("messages") or []]}
    out["nota"] = ("El enlace AGREGA los productos al carrito de quien lo abre: si ya tenía cosas en el carrito, se suman. "
                   "No guarda dirección ni pago; el usuario elige entrega y paga por su cuenta.")
    guardar(os.path.join(d, f"carrito-{t}.json"), out)
    escribir_reporte(d, cargar(os.path.join(d, "boleta.json")), comp)
    print(json.dumps(out, ensure_ascii=False, indent=2))
    sys.exit(0 if not dif else 3)


def cmd_redactar(a):
    try:
        from PIL import Image, ImageDraw, ImageOps
    except ImportError:
        die("Falta Pillow (pip install pillow). Alternativa: tapar los datos a mano antes de publicar la foto.")
    im = ImageOps.exif_transpose(Image.open(a.entrada)).convert("RGB")
    W, H = im.size
    dr = ImageDraw.Draw(im)
    for c in a.cajas:
        try:
            x0, y0, x1, y1 = (float(v) for v in c.split(","))
        except ValueError:
            die(f"Caja inválida {c!r}. Formato: x0,y0,x1,y1 en fracciones 0-1 del ancho/alto.")
        dr.rectangle([x0 * W, y0 * H, x1 * W, y1 * H], fill=(20, 20, 20))
    im.save(a.salida, quality=92)  # al re-guardar sin exif se pierde también la ubicación GPS de la foto
    print(f"Guardado {a.salida} con {len(a.cajas)} zona(s) tapada(s). Revisa la imagen antes de publicarla.")


def main():
    p = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    sp = p.add_subparsers(dest="cmd", required=True)
    s = sp.add_parser("validar"); s.add_argument("boleta"); s.set_defaults(f=cmd_validar)
    s = sp.add_parser("buscar"); s.add_argument("--tienda", required=True, choices=list(TIENDAS))
    s.add_argument("--q"); s.add_argument("--ean"); s.add_argument("-n", type=int, default=8); s.set_defaults(f=cmd_buscar)
    s = sp.add_parser("candidatos"); s.add_argument("boleta"); s.add_argument("--out", required=True)
    s.add_argument("--tiendas", default=",".join(TIENDAS)); s.add_argument("-n", type=int, default=8)
    s.add_argument("--forzar", action="store_true"); s.set_defaults(f=cmd_candidatos)
    s = sp.add_parser("cotizar"); s.add_argument("dir"); s.add_argument("--ubigeo")
    s.add_argument("--cobertura-min", dest="cobertura_min", type=float, default=0.7)
    s.add_argument("--sin-simulacion", action="store_true"); s.set_defaults(f=cmd_cotizar)
    s = sp.add_parser("carrito"); s.add_argument("dir"); s.add_argument("--tienda", required=True, choices=list(TIENDAS)); s.set_defaults(f=cmd_carrito)
    s = sp.add_parser("redactar"); s.add_argument("entrada"); s.add_argument("salida")
    s.add_argument("--cajas", nargs="+", required=True); s.set_defaults(f=cmd_redactar)
    a = p.parse_args()
    if a.cmd == "buscar" and not (a.q or a.ean):
        die("buscar necesita --q o --ean")
    try:
        a.f(a)
    except RuntimeError as e:
        die(str(e), 4)


if __name__ == "__main__":
    main()
