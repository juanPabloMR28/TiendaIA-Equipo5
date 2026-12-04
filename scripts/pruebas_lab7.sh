#!/usr/bin/env bash
# Lab. 7, Parte E: pruebas 1, 4, 5, 6 y 7. Uso: bash scripts/pruebas_lab7.sh 2>&1 | tee docs/lab7/pruebas.txt
export MSYS_NO_PATHCONV=1 REQUESTS_CA_BUNDLE=root.crt
C="--cacert root.crt --ssl-no-revoke"
env_() { grep "^$1=" .env | tail -1 | cut -d= -f2- | tr -d '"' | tr -d "'" | tr -d '\r'; }
tok() { curl -s $C -X POST https://localhost/api/auth/login -H "Content-Type: application/json" -d "{\"usuario\":\"admin\",\"contrasena\":\"$(env_ ADMIN_PASSWORD)\"}" | python -c "import sys,json;print(json.load(sys.stdin)['access_token'])"; }
sql() { echo "$1" | docker compose exec -T mysql sh -c 'mysql -uroot -p"$MYSQL_ROOT_PASSWORD" tienda 2>/dev/null'; }
TOKEN=$(tok); H="Authorization: Bearer $TOKEN"

echo "##### PRUEBA 1: rendimiento (bench_cifrado.py)"
python scripts/bench_cifrado.py

echo; echo "##### PRUEBA 4: integridad (se altera 1 caracter de correo_cif)"
ID=$(curl -s $C -X POST https://localhost/api/clientes -H "$H" -H "Content-Type: application/json" -d '{"nombre":"Prueba Integridad","correo":"integridad@ejemplo.com"}' | python -c "import sys,json;print(json.load(sys.stdin)['id'])")
echo "cliente creado id=$ID"
sql "UPDATE clientes SET correo_cif = INSERT(correo_cif, 20, 1, IF(SUBSTRING(correo_cif, 20, 1) = 'A', 'B', 'A')) WHERE id = $ID;"
curl -s -w "\n HTTP %{http_code}\n" $C -H "$H" https://localhost/api/clientes/$ID
curl -s -o /dev/null -w "DELETE -> HTTP %{http_code} (esperado 204)\n" $C -X DELETE -H "$H" https://localhost/api/clientes/$ID

echo; echo "##### PRUEBA 5: indice ciego"
curl -s -G $C -H "$H" --data-urlencode "correo= ANA@Ejemplo.COM " https://localhost/api/clientes/buscar; echo
curl -s -w "\n HTTP %{http_code} (esperado 409)\n" $C -X POST https://localhost/api/clientes -H "$H" -H "Content-Type: application/json" -d '{"nombre":"Repetido","correo":"ana@ejemplo.com"}'

echo; echo "##### PRUEBA 6: llave incorrecta"
cp secretos/clave_datos.txt secretos/clave_datos.bak
python -c "import os,base64;print(base64.b64encode(os.urandom(32)).decode())" > secretos/clave_datos.txt
docker compose --env-file .env --env-file .env.claves up -d --force-recreate clientes >/dev/null 2>&1; sleep 10
curl -s -w "\n HTTP %{http_code} (esperado 500)\n" $C -H "$H" https://localhost/api/clientes/1
cp secretos/clave_datos.bak secretos/clave_datos.txt
docker compose --env-file .env --env-file .env.claves up -d --force-recreate clientes >/dev/null 2>&1; sleep 10
curl -s -w "\n HTTP %{http_code} (llave buena)\n" $C -H "$H" https://localhost/api/clientes/1
rm secretos/clave_datos.bak

echo; echo "##### PRUEBA 7: TLS"
curl -sI http://localhost/ | head -n 3
openssl s_client -connect localhost:443 -servername localhost -tls1_2 </dev/null 2>/dev/null | grep -E "Protocol|Cipher"
openssl s_client -connect localhost:443 -servername localhost -tls1_1 -cipher 'DEFAULT:@SECLEVEL=0' </dev/null 2>&1 | head -n 4
