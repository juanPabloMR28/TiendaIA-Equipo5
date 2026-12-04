"""Parte F: vuelve a cifrar todos los correos con una llave de datos nueva.

Corre DENTRO del contenedor clientes (ahí existen DATABASE_URL y la red de MySQL).
Uso: CLAVE_ANTERIOR=<b64> CLAVE_NUEVA=<b64> python /tmp/rotar_clave_datos.py
"""
import base64
import os
import time

from cryptography.hazmat.primitives.ciphers.aead import AESGCM
from sqlalchemy import create_engine, text

vieja = AESGCM(base64.b64decode(os.environ["CLAVE_ANTERIOR"]))
nueva = AESGCM(base64.b64decode(os.environ["CLAVE_NUEVA"]))
CONTEXTO = b"tiendaia"  # el mismo valor por omisión de cripto.py
engine = create_engine(os.environ["DATABASE_URL"])
inicio = time.perf_counter()
with engine.begin() as c:  # una transacción: o se rotan todos o ninguno
    filas = c.execute(text("SELECT id, correo_cif FROM clientes")).all()
    for id_, token in filas:
        # 1) base64 -> bytes; los primeros 12 bytes son el nonce
        crudo = base64.b64decode(token)
        # 2) descifrar con la llave vieja (InvalidTag si no es la correcta)
        claro = vieja.decrypt(crudo[:12], crudo[12:], CONTEXTO)
        # y volver a cifrar con la nueva y un nonce NUEVO (nunca reutilizar el anterior)
        nonce = os.urandom(12)
        nuevo = base64.b64encode(nonce + nueva.encrypt(nonce, claro, CONTEXTO)).decode()
        # 3) guardar el dato recifrado (se confirma al salir del with)
        c.execute(text("UPDATE clientes SET correo_cif = :c WHERE id = :i"),
                  {"c": nuevo, "i": id_})
print(f"{len(filas)} clientes recifrados en {time.perf_counter() - inicio:.1f} s")
