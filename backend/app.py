import datetime
import os
import socket
import boto3
import jwt
from flask import Flask, jsonify, request

app = Flask(__name__)

AWS_REGION = os.getenv("AWS_REGION", "us-east-1")
SSM_PREFIX = os.getenv("SSM_PREFIX", "")
INSTANCE_AZ = os.getenv("INSTANCE_AZ", socket.gethostname())

_secrets_cache = {}


def get_secret(env_name: str, ssm_key: str) -> str:
    if env_name in _secrets_cache:
        return _secrets_cache[env_name]

    val = os.getenv(env_name)
    if val:
        _secrets_cache[env_name] = val
        return val

    if SSM_PREFIX:
        ssm = boto3.client("ssm", region_name=AWS_REGION)
        resp = ssm.get_parameter(Name=f"{SSM_PREFIX}/{ssm_key}", WithDecryption=True)
        val = resp["Parameter"]["Value"]
        _secrets_cache[env_name] = val
        return val

    raise RuntimeError(f"Secreto no configurado: {env_name}")


LIQUIDACIONES_DATA = [
    {
        "id": "LIQ-2026-001",
        "guia_despacho": "GDE-88412",
        "transportista": "Transportes Sur Austral Ltda.",
        "ruta": "Temuco -> Concepción",
        "monto_clp": 1850000,
        "estado": "AUTORIZADA",
    },
    {
        "id": "LIQ-2026-002",
        "guia_despacho": "GDE-88419",
        "transportista": "Logística Araucanía SpA",
        "ruta": "Osorno -> Puerto Montt",
        "monto_clp": 2430000,
        "estado": "PAGADA",
    },
    {
        "id": "LIQ-2026-003",
        "guia_despacho": "GDE-88425",
        "transportista": "Carga Los Ríos S.A.",
        "ruta": "Valdivia -> Chillán",
        "monto_clp": 1390000,
        "estado": "EN_VALIDACION",
    },
]


@app.route("/health", methods=["GET"])
@app.route("/api/health", methods=["GET"])
def health():
    return jsonify(
        {"status": "ok", "service": "LogixPay-API", "node": INSTANCE_AZ}
    ), 200


@app.route("/api/v1/auth/login", methods=["POST"])
def login():
    data = request.get_json(silent=True) or {}
    username = data.get("username", "")
    password = data.get("password", "")

    expected_user = get_secret("APP_USER", "app_user")
    expected_pass = get_secret("APP_PASS", "app_pass")
    jwt_secret = get_secret("JWT_SECRET", "jwt_secret")

    if username != expected_user or password != expected_pass:
        return jsonify({"error": "Credenciales inválidas"}), 401

    payload = {
        "sub": username,
        "role": "operador",
        "exp": datetime.datetime.now(datetime.timezone.utc)
        + datetime.timedelta(hours=1),
    }
    token = jwt.encode(payload, jwt_secret, algorithm="HS256")
    return jsonify({"access_token": token, "token_type": "Bearer"}), 200


@app.route("/api/v1/liquidaciones", methods=["GET"])
def liquidaciones():
    auth_header = request.headers.get("Authorization", "")
    if not auth_header.startswith("Bearer "):
        return jsonify({"error": "Token requerido"}), 401

    token = auth_header.split(" ", 1)[1].strip()
    jwt_secret = get_secret("JWT_SECRET", "jwt_secret")

    try:
        claims = jwt.decode(token, jwt_secret, algorithms=["HS256"])
    except jwt.ExpiredSignatureError:
        return jsonify({"error": "Token expirado"}), 401
    except jwt.InvalidTokenError:
        return jsonify({"error": "Token inválido"}), 401

    return jsonify(
        {
            "usuario": claims["sub"],
            "node": INSTANCE_AZ,
            "total": len(LIQUIDACIONES_DATA),
            "liquidaciones": LIQUIDACIONES_DATA,
        }
    ), 200


if __name__ == "__main__":
    app.run(host="0.0.0.0", port=5000)