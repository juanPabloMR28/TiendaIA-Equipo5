"""Parte F: rota la llave maestra de los respaldos SIN recifrar los datos.

Para cada sobre del bucket: descifra la llave de datos con la maestra anterior,
la cifra con la nueva (nonce nuevo) y sube el sobre con la misma clave de objeto.
Los campos "datos" y "sha256_claro" no se tocan.
Uso: CLAVE_MAESTRA_ANTERIOR=<b64> CLAVE_MAESTRA=<b64> python scripts/rotar_maestra.py
Requiere S3_ENDPOINT, S3_ACCESS_KEY y S3_SECRET_KEY (identidad admin).
"""
import base64
import json
import os
import time

import boto3
from cryptography.hazmat.primitives.ciphers.aead import AESGCM

ANTERIOR = AESGCM(base64.b64decode(os.environ["CLAVE_MAESTRA_ANTERIOR"]))
NUEVA = AESGCM(base64.b64decode(os.environ["CLAVE_MAESTRA"]))
BUCKET = os.getenv("S3_BUCKET_RESPALDOS", "tiendaia-respaldos")
s3 = boto3.client("s3", endpoint_url=os.getenv("S3_ENDPOINT"),
                  aws_access_key_id=os.getenv("S3_ACCESS_KEY"),
                  aws_secret_access_key=os.getenv("S3_SECRET_KEY"),
                  region_name=os.getenv("S3_REGION", "us-east-1"))

inicio = time.perf_counter()
objetos = recifrados = total = 0
for pagina in s3.get_paginator("list_objects_v2").paginate(Bucket=BUCKET):
    for obj in pagina.get("Contents", []):
        clave = obj["Key"]
        sobre = json.loads(s3.get_object(Bucket=BUCKET, Key=clave)["Body"].read())
        k = base64.b64decode(sobre["llave_cifrada"])
        llave_datos = ANTERIOR.decrypt(k[:12], k[12:], None)  # InvalidTag si no es la anterior
        n = os.urandom(12)  # nonce nuevo para la nueva cifra
        sobre["llave_cifrada"] = base64.b64encode(n + NUEVA.encrypt(n, llave_datos, None)).decode()
        s3.put_object(Bucket=BUCKET, Key=clave, Body=json.dumps(sobre).encode())
        objetos += 1
        recifrados += len(llave_datos)  # bytes realmente recifrados (32 por respaldo)
        total += obj["Size"]
print(f"{objetos} respaldos rotados en {time.perf_counter() - inicio:.2f} s: "
      f"{recifrados} bytes recifrados de {total} bytes en total")
