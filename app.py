import os
import socket
import datetime
from flask import Flask, request, jsonify
from flask_sqlalchemy import SQLAlchemy
from google.cloud import storage

app = Flask(__name__)

# ── Base de datos (Cloud SQL vía socket Unix o URL de env) ──────────────────
DB_USER = os.environ.get("DB_USER", "appuser")
DB_PASS = os.environ.get("DB_PASS", "secret")
DB_NAME = os.environ.get("DB_NAME", "appdb")
DB_HOST = os.environ.get("DB_HOST", "localhost")          # IP pública o socket
INSTANCE_CONN = os.environ.get("CLOUD_SQL_CONN", "")      # proyecto:region:inst

if INSTANCE_CONN:
    # Conexión vía Cloud SQL Auth Proxy (socket Unix en Cloud Run)
    db_uri = (
        f"postgresql+pg8000://{DB_USER}:{DB_PASS}@/{DB_NAME}"
        f"?unix_sock=/cloudsql/{INSTANCE_CONN}/.s.PGSQL.5432"
    )
else:
    db_uri = f"postgresql+pg8000://{DB_USER}:{DB_PASS}@{DB_HOST}/{DB_NAME}"

app.config["SQLALCHEMY_DATABASE_URI"] = db_uri
app.config["SQLALCHEMY_TRACK_MODIFICATIONS"] = False

db = SQLAlchemy(app)

# ── Bucket de GCS ───────────────────────────────────────────────────────────
BUCKET_NAME = os.environ.get("GCS_BUCKET", "cr-demo-bucket")


# ── Modelos ─────────────────────────────────────────────────────────────────
class Mensaje(db.Model):
    __tablename__ = "mensajes"
    id        = db.Column(db.Integer, primary_key=True)
    texto     = db.Column(db.String(256), nullable=False)
    hostname  = db.Column(db.String(128))
    creado_en = db.Column(db.DateTime, default=datetime.datetime.utcnow)

    def to_dict(self):
        return {
            "id":        self.id,
            "texto":     self.texto,
            "hostname":  self.hostname,
            "creado_en": self.creado_en.isoformat(),
        }


# ── Rutas ───────────────────────────────────────────────────────────────────
@app.route("/")
def index():
    return jsonify({
        "mensaje":  "Hola desde Cloud Run",
        "hostname": socket.gethostname(),
        "version":  "1.0.0",
    })


@app.route("/health")
def health():
    try:
        db.session.execute(db.text("SELECT 1"))
        db_ok = True
    except Exception:
        db_ok = False
    return jsonify({
        "status":   "ok" if db_ok else "degraded",
        "database": "up" if db_ok else "down",
        "hostname": socket.gethostname(),
    }), 200 if db_ok else 503


@app.route("/mensajes", methods=["GET"])
def listar_mensajes():
    items = Mensaje.query.order_by(Mensaje.creado_en.desc()).limit(20).all()
    return jsonify([m.to_dict() for m in items])


@app.route("/mensajes", methods=["POST"])
def crear_mensaje():
    data = request.get_json(force=True)
    if not data or "texto" not in data:
        return jsonify({"error": "Campo 'texto' requerido"}), 400
    m = Mensaje(texto=data["texto"], hostname=socket.gethostname())
    db.session.add(m)
    db.session.commit()
    return jsonify(m.to_dict()), 201


@app.route("/upload", methods=["POST"])
def upload_file():
    """Sube un archivo al bucket de GCS y retorna la URL pública."""
    if "file" not in request.files:
        return jsonify({"error": "No se envió ningún archivo"}), 400
    f = request.files["file"]
    if f.filename == "":
        return jsonify({"error": "Nombre de archivo vacío"}), 400

    client = storage.Client()
    bucket = client.bucket(BUCKET_NAME)
    blob   = bucket.blob(f"uploads/{f.filename}")
    blob.upload_from_file(f, content_type=f.content_type)

    url = f"https://storage.googleapis.com/{BUCKET_NAME}/uploads/{f.filename}"
    return jsonify({"url": url, "nombre": f.filename}), 201


@app.route("/archivos", methods=["GET"])
def listar_archivos():
    """Lista los objetos en el bucket GCS."""
    client  = storage.Client()
    bucket  = client.bucket(BUCKET_NAME)
    blobs   = list(bucket.list_blobs(prefix="uploads/"))
    archivos = [
        {
            "nombre": b.name,
            "tamaño": b.size,
            "url":    f"https://storage.googleapis.com/{BUCKET_NAME}/{b.name}",
        }
        for b in blobs
    ]
    return jsonify(archivos)


# ── Inicialización ───────────────────────────────────────────────────────────
if __name__ == "__main__":
    with app.app_context():
        db.create_all()
    port = int(os.environ.get("PORT", 8080))
    app.run(host="0.0.0.0", port=port, debug=False)
