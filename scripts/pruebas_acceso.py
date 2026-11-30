"""Matriz de pruebas de acceso de TiendaIA (Laboratorio 6).

Uso (desde la raíz del repositorio, con el sistema levantado):
    python scripts/pruebas_acceso.py http://localhost:8081
Lee ADMIN_PASSWORD, JWT_SECRET, CLAVE_VENDEDOR y CLAVE_ANALISTA del archivo .env.
"""
import base64
import json
import subprocess
import sys
import time

import jwt  # PyJWT: para fabricar un token expirado
import requests  # cliente HTTP

GW = sys.argv[1] if len(sys.argv) > 1 else "http://localhost:8081"
ENV = {}
for linea in open(".env", encoding="utf-8"):
    linea = linea.strip()
    if "=" in linea and not linea.startswith("#"):
        k, v = linea.split("=", 1)
        ENV[k] = v

CLAVES = {"admin": ENV["ADMIN_PASSWORD"],
          "vendedor": ENV["CLAVE_VENDEDOR"],
          "analista": ENV["CLAVE_ANALISTA"]}
CLIENTE_ID, PRODUCTO_ID = 1, 1  # IDs que existan en su base

resultados = []  # (prueba, esperado, obtenido)


def login(usuario):
    """Devuelve el JWT del usuario (falla si la contraseña es incorrecta)."""
    r = requests.post(f"{GW}/api/auth/login", timeout=10,
                      json={"usuario": usuario, "contrasena": CLAVES[usuario]})
    r.raise_for_status()
    return r.json()["access_token"]


def alterar(token):
    """Cambia los roles a ["admin"] en la carga útil SIN volver a firmar."""
    cab, carga, firma = token.split(".")
    datos = json.loads(base64.urlsafe_b64decode(carga + "=" * (-len(carga) % 4)))
    datos["roles"] = ["admin"]
    nueva = base64.urlsafe_b64encode(json.dumps(datos).encode()).decode()
    return f"{cab}.{nueva.rstrip('=')}.{firma}"


def probar(nombre, esperado, metodo, ruta, token=None, cuerpo=None):
    """Hace la petición por el gateway y anota el código obtenido."""
    cab = {"Authorization": f"Bearer {token}"} if token else {}
    r = requests.request(metodo, f"{GW}{ruta}", json=cuerpo, headers=cab, timeout=60)
    resultados.append((nombre, esperado, r.status_code))
    time.sleep(0.15)  # evita el 429 del perímetro (10 peticiones por segundo)


def directo(nombre, esperado, clave=""):
    """Llama a Clientes DENTRO de la red de Docker, sin pasar por el gateway."""
    codigo = ("import requests; print(requests.get('http://clientes:8000/clientes',"
              f" headers={{'x-api-key': '{clave}'}}).status_code)")
    salida = subprocess.run(["docker", "compose", "exec", "-T", "ventas",
                             "python", "-c", codigo], capture_output=True, text=True)
    resultados.append((nombre, esperado, int(salida.stdout.strip() or 0)))


def almacenamiento():
    """Ejecuta probar_svc_imagenes.py dentro de Imágenes y revisa las dos denegaciones."""
    entrada = open("scripts/probar_svc_imagenes.py", encoding="utf-8").read()
    salida = subprocess.run(["docker", "compose", "exec", "-T", "imagenes", "python", "-"],
                            input=entrada, capture_output=True, text=True).stdout
    for linea, nombre in (("escribir en respaldos", "svc-imagenes escribe en otro bucket"),
                          ("crear un bucket", "svc-imagenes crea un bucket")):
        fila = [l for l in salida.splitlines() if l.startswith(linea)]
        denegado = bool(fila) and "DENEGADO" in fila[0]
        resultados.append((nombre, "AccessDenied", "AccessDenied" if denegado else "PERMITIDO"))


T = {u: login(u) for u in CLAVES}  # un token por rol
expirado = jwt.encode({"sub": "admin", "roles": ["admin"], "exp": int(time.time()) - 60},
                      ENV["JWT_SECRET"], "HS256")
correo = f"prueba{int(time.time())}@ejemplo.com"  # nuevo en cada ejecución (evita 409)
venta = {"cliente_id": CLIENTE_ID, "producto_id": PRODUCTO_ID, "cantidad": 1}

# --- Autenticación (401) ---
probar("login con contraseña incorrecta", 401, "POST", "/api/auth/login",
       cuerpo={"usuario": "admin", "contrasena": "incorrecta"})
probar("GET clientes sin token", 401, "GET", "/api/clientes")
probar("GET clientes con token alterado", 401, "GET", "/api/clientes", alterar(T["vendedor"]))
probar("GET clientes con token expirado", 401, "GET", "/api/clientes", expirado)
# --- Público ---
probar("GET productos sin token", 200, "GET", "/api/productos")
# --- Vendedor ---
probar("vendedor: POST productos", 403, "POST", "/api/productos", T["vendedor"],
       {"nombre": "Prueba", "precio": 1.0})
probar("vendedor: POST clientes", 201, "POST", "/api/clientes", T["vendedor"],
       {"nombre": "Prueba", "correo": correo})
probar("vendedor: POST ventas", 201, "POST", "/api/ventas", T["vendedor"], venta)
probar("vendedor: DELETE clientes/1", 403, "DELETE", "/api/clientes/1", T["vendedor"])
# --- Analista ---
probar("analista: POST ventas", 403, "POST", "/api/ventas", T["analista"], venta)
probar("analista: GET ventas", 200, "GET", "/api/ventas", T["analista"])
probar("analista: POST ia/train", 403, "POST", "/api/ia/train", T["analista"])
# --- Admin (necesita al menos 30 ventas: generar_carga.py) ---
probar("admin: POST ia/train", 200, "POST", "/api/ia/train", T["admin"])
# --- Entre servicios (dentro de la red) ---
directo("Clientes directo sin clave", 401)
directo("Clientes directo con clave falsa", 403, "tia_falsa")
# --- Almacenamiento ---
almacenamiento()

# TODO (Parte E, Paso 3): clave revocada de Ventas (se prueba a mano por la caché de 60 s).
# TODO (Parte F): pruebas de RabbitMQ. (Parte G): revocación y auditoría.

print(f"{'Prueba':45} {'Esperado':>12} {'Obtenido':>12}")
for nombre, esperado, obtenido in resultados:
    marca = "OK" if str(esperado) == str(obtenido) else "FALLA"
    print(f"{nombre:45} {str(esperado):>12} {str(obtenido):>12} {marca}")