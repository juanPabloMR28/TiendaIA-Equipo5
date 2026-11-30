"""Lab. 6, Parte G: mide cuánto tarda en surtir efecto la revocación de la API Key de Ventas.
Uso: python scripts/medir_revocacion.py http://localhost:8081
"""
import re
import sys
import time

import requests

GW = sys.argv[1] if len(sys.argv) > 1 else "http://localhost:8081"
ENV = {}
for l in open(".env", encoding="utf-8"):
    if "=" in l and not l.startswith("#"):
        k, v = l.strip().split("=", 1)
        ENV[k] = v


def login(usuario, contrasena):
    r = requests.post(f"{GW}/api/auth/login", json={"usuario": usuario, "contrasena": contrasena}, timeout=10)
    r.raise_for_status()
    return {"Authorization": f"Bearer {r.json()['access_token']}"}


admin, vendedor = login("admin", ENV["ADMIN_PASSWORD"]), login("vendedor", ENV["CLAVE_VENDEDOR"])
venta = {"cliente_id": 1, "producto_id": 1, "cantidad": 1}


def registrar():
    return requests.post(f"{GW}/api/ventas", json=venta, headers=vendedor, timeout=30).status_code


# 1) Calentar la caché: dos ventas correctas antes de revocar
for _ in range(2):
    print("antes de revocar:", registrar())
    time.sleep(1)

# 2) Revocar y empezar a contar
r = requests.delete(f"{GW}/api/auth/servicios/ventas", headers=admin, timeout=10)
inicio = time.time()
print("revocación:", r.status_code, "(esperado 204)")

# 3) Una venta cada 5 s hasta el primer fallo (máximo 90 s)
while time.time() - inicio < 90:
    time.sleep(5)
    codigo = registrar()
    print(f"+{time.time() - inicio:5.1f} s -> {codigo}")
    if codigo != 201:
        print(f"\nPRIMER FALLO a los {time.time() - inicio:.1f} s de revocar")
        break

# 4) Restaurar: emitir clave nueva y escribirla en .env.claves
nueva = requests.post(f"{GW}/api/auth/servicios", json={"servicio": "ventas"}, headers=admin, timeout=10).json()["api_key"]
texto = open(".env.claves", encoding="utf-8").read()
open(".env.claves", "w", encoding="utf-8").write(re.sub(r"API_KEY_VENTAS=.*", f"API_KEY_VENTAS={nueva}", texto))
print("Clave nueva guardada. Ejecute:\n  docker compose --env-file .env --env-file .env.claves up -d ventas")