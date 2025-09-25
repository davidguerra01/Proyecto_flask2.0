from __future__ import annotations
from flask import Flask, render_template, request, redirect, url_for, flash, jsonify
from typing import Dict, Set, List, Optional
from dataclasses import dataclass
import sqlite3
import os, json, csv

# ==== Config básica ====
DB_PATH = None  # se establece dentro de create_app() con ruta absoluta

def get_conn():
    con = sqlite3.connect(DB_PATH)
    con.row_factory = sqlite3.Row
    con.execute("PRAGMA foreign_keys = ON;")
    return con

def init_db():
    with get_conn() as con:
        con.execute(
            '''CREATE TABLE IF NOT EXISTS productos (
                   id INTEGER PRIMARY KEY,
                   nombre TEXT NOT NULL,
                   cantidad INTEGER NOT NULL CHECK (cantidad >= 0),
                   precio REAL NOT NULL CHECK (precio >= 0)
               );'''
        )
        con.commit()

# ====== Dominio (POO) ======
@dataclass
class Producto:
    id: int
    nombre: str
    cantidad: int
    precio: float

# ====== DAO (SQLite) ======
class ProductoDAO:
    def __init__(self, db_path: str = None):
        self.db_path = db_path or DB_PATH
    def _conn(self):
        return get_conn()
    def insertar(self, p: Producto) -> None:
        with self._conn() as con:
            con.execute(
                "INSERT INTO productos (id, nombre, cantidad, precio) VALUES (?, ?, ?, ?);",
                (p.id, p.nombre, p.cantidad, p.precio),
            )
            con.commit()
    def actualizar(self, p: Producto) -> None:
        with self._conn() as con:
            con.execute(
                "UPDATE productos SET nombre=?, cantidad=?, precio=? WHERE id=?;",
                (p.nombre, p.cantidad, p.precio, p.id),
            )
            con.commit()
    def eliminar(self, id_: int) -> None:
        with self._conn() as con:
            con.execute("DELETE FROM productos WHERE id=?;", (id_,))
            con.commit()
    def obtener(self, id_: int) -> Optional[Producto]:
        with self._conn() as con:
            cur = con.execute(
                "SELECT id, nombre, cantidad, precio FROM productos WHERE id=?;", (id_,)
            )
            row = cur.fetchone()
            if row:
                return Producto(row["id"], row["nombre"], row["cantidad"], row["precio"])
            return None
    def listar(self) -> List[Producto]:
        with self._conn() as con:
            cur = con.execute("SELECT id, nombre, cantidad, precio FROM productos ORDER BY id;")
            return [Producto(r["id"], r["nombre"], r["cantidad"], r["precio"]) for r in cur.fetchall()]
    def buscar_por_nombre(self, term: str) -> List[Producto]:
        like = f"%{term.lower()}%"
        with self._conn() as con:
            cur = con.execute(
                "SELECT id, nombre, cantidad, precio FROM productos WHERE LOWER(nombre) LIKE ? ORDER BY nombre;",
                (like,),
            )
            return [Producto(r["id"], r["nombre"], r["cantidad"], r["precio"]) for r in cur.fetchall()]

# ====== Servicio con colecciones en memoria ======
class InventarioService:
    def __init__(self, dao: ProductoDAO):
        self.dao = dao
        self._items: Dict[int, Producto] = {}
        self._idx_nombre: Dict[str, Set[int]] = {}
        self._load()
    def _norm(self, s: str) -> str:
        return s.strip().lower()
    def _index(self, p: Producto):
        self._items[p.id] = p
        key = self._norm(p.nombre)
        self._idx_nombre.setdefault(key, set()).add(p.id)
    def _deindex(self, p: Producto):
        self._items.pop(p.id, None)
        key = self._norm(p.nombre)
        if key in self._idx_nombre:
            self._idx_nombre[key].discard(p.id)
            if not self._idx_nombre[key]:
                del self._idx_nombre[key]
    def _reindex_nombre(self, p: Producto, nombre_anterior: str):
        old_key = self._norm(nombre_anterior)
        if old_key in self._idx_nombre:
            self._idx_nombre[old_key].discard(p.id)
            if not self._idx_nombre[old_key]:
                del self._idx_nombre[old_key]
        self._idx_nombre.setdefault(self._norm(p.nombre), set()).add(p.id)
    def _load(self):
        for p in self.dao.listar():
            self._index(p)
    def crear(self, p: Producto):
        if p.id in self._items:
            raise ValueError("ID ya existe.")
        self.dao.insertar(p)
        self._index(p)
    def actualizar(self, id_: int, nombre: Optional[str]=None, cantidad: Optional[int]=None, precio: Optional[float]=None):
        p = self._items.get(id_)
        if not p: raise KeyError("Producto no encontrado.")
        nombre_anterior = p.nombre
        if nombre is not None:
            nombre = nombre.strip()
            if not nombre: raise ValueError("Nombre vacío.")
            p.nombre = nombre
        if cantidad is not None:
            if cantidad < 0: raise ValueError("Cantidad negativa.")
            p.cantidad = cantidad
        if precio is not None:
            if precio < 0: raise ValueError("Precio negativo.")
            p.precio = precio
        self.dao.actualizar(p)
        if nombre is not None:
            self._reindex_nombre(p, nombre_anterior)
    def eliminar(self, id_: int):
        p = self._items.get(id_)
        if not p: raise KeyError("Producto no encontrado.")
        self.dao.eliminar(id_)
        self._deindex(p)
    def obtener(self, id_: int) -> Optional[Producto]:
        return self._items.get(id_)
    def listar(self) -> List[Producto]:
        return [self._items[k] for k in sorted(self._items.keys())]
    def buscar(self, term: str) -> List[Producto]:
        t = self._norm(term)
        results = set()
        if t in self._idx_nombre:
            results |= self._idx_nombre[t]
        for key in list(self._idx_nombre.keys()):
            if key.startswith(t) and key != t:
                results |= self._idx_nombre[key]
        productos = [self._items[i] for i in sorted(results)]
        if not productos:
            productos = self.dao.buscar_por_nombre(term)
        seen, uniq = set(), []
        for p in productos:
            if p.id not in seen:
                uniq.append(p); seen.add(p.id)
        return uniq

# ========= SQLAlchemy (usuarios.db) =========
from flask_sqlalchemy import SQLAlchemy
db = SQLAlchemy()

class Usuario(db.Model):
    id = db.Column(db.Integer, primary_key=True)
    nombre = db.Column(db.String(50), nullable=False)
    correo = db.Column(db.String(100), nullable=False)

# ========= Factory principal =========
def create_app():
    app = Flask(__name__)
    app.secret_key = "dev-secret"

    # === Rutas absolutas seguras (instance folder) ===
    os.makedirs(app.instance_path, exist_ok=True)
    datos_dir = os.path.join(app.instance_path, "datos")
    db_dir    = os.path.join(app.instance_path, "database")
    os.makedirs(datos_dir, exist_ok=True)
    os.makedirs(db_dir, exist_ok=True)

    # Inventario (sqlite3 nativo) -> instance/inventario.db
    global DB_PATH
    DB_PATH = os.path.join(app.instance_path, "inventario.db")

    # Paths para TXT/JSON/CSV (en instance/datos)
    TXT_PATH  = os.path.join(datos_dir, "datos.txt")
    JSON_PATH = os.path.join(datos_dir, "datos.json")
    CSV_PATH  = os.path.join(datos_dir, "datos.csv")

    # ==== SQLAlchemy (SQLite usuarios.db) ====
    usuarios_db_path = os.path.join(db_dir, "usuarios.db")
    app.config["SQLALCHEMY_DATABASE_URI"] = "sqlite:///" + usuarios_db_path.replace("\\", "/")
    app.config["SQLALCHEMY_TRACK_MODIFICATIONS"] = False
    db.init_app(app)
    with app.app_context():
        db.create_all()

    # Inventario (SQLite plano)
    init_db()
    dao = ProductoDAO()
    inv = InventarioService(dao)

    # Semillas si vacío
    if not inv.listar():
        for seed in [
            Producto(1, "Pan integral 500g", 30, 1.20),
            Producto(2, "Harina de trigo 1kg", 20, 1.00),
            Producto(3, "Levadura seca 10g", 100, 0.15),
            Producto(4, "Azúcar 1kg", 25, 1.10),
            Producto(5, "Bandejas plásticas", 50, 0.05),
        ]:
            try: inv.crear(seed)
            except Exception: pass

    # ====== Rutas ======
    @app.get("/")
    def index():
        q = request.args.get("q", "").strip()
        productos = inv.buscar(q) if q else inv.listar()
        return render_template("index.html", productos=productos, q=q)

    @app.post("/crear")
    def crear():
        try:
            id_ = int(request.form["id"])
            nombre = request.form["nombre"].strip()
            cantidad = int(request.form["cantidad"])
            precio = float(request.form["precio"])
            inv.crear(Producto(id_, nombre, cantidad, precio))
            flash("Producto creado.", "success")
        except Exception as e:
            flash(f"Error: {e}", "danger")
        return redirect(url_for("index"))

    # <<< añadido para evitar 405 cuando alguien abre /crear con GET >>>
    @app.get("/crear")
    def crear_get_redirect():
        return redirect(url_for("formulario"))
    # <<< fin añadido >>>

    @app.post("/eliminar/<int:id_>")
    def eliminar(id_):
        try:
            inv.eliminar(id_)
            flash("Producto eliminado.", "info")
        except Exception as e:
            flash(f"Error: {e}", "danger")
        return redirect(url_for("index"))

    @app.post("/actualizar/<int:id_>")
    def actualizar(id_):
        try:
            nombre = request.form.get("nombre", None)
            cantidad = request.form.get("cantidad", None)
            precio = request.form.get("precio", None)
            inv.actualizar(
                id_,
                nombre=nombre if nombre is not None and nombre.strip() != "" else None,
                cantidad=int(cantidad) if cantidad not in (None, "",) else None,
                precio=float(precio) if precio not in (None, "",) else None,
            )
            flash("Producto actualizado.", "success")
        except Exception as e:
            flash(f"Error: {e}", "danger")
        return redirect(url_for("index"))

    # API JSON
    @app.get("/api/productos")
    def api_listar():
        data = [p.__dict__ for p in inv.listar()]
        return jsonify(data)

    # ---- Vistas de Persistencia (formularios/archivos) ----
    @app.get("/formulario")
    def formulario():
        return render_template("formulario.html")

    # TXT
    @app.post("/guardar_txt")
    def guardar_txt():
        contenido = request.form.get("contenido", "").strip()
        with open(TXT_PATH, "a", encoding="utf-8") as f:
            f.write(contenido + "\n")
        flash("Dato guardado en TXT.", "success")
        return redirect(url_for("formulario"))

    @app.get("/leer_txt")
    def leer_txt():
        if not os.path.exists(TXT_PATH):
            lineas = []
        else:
            with open(TXT_PATH, "r", encoding="utf-8") as f:
                lineas = [l.rstrip("\n") for l in f.readlines()]
        return render_template("resultado.html", datos=lineas, tipo="TXT")

    # JSON
    @app.post("/guardar_json")
    def guardar_json():
        registro = {
            "nombre": request.form.get("nombre_json", ""),
            "valor": request.form.get("valor_json", ""),
        }
        datos = []
        if os.path.exists(JSON_PATH):
            try:
                with open(JSON_PATH, "r", encoding="utf-8") as f:
                    datos = json.load(f)
            except Exception:
                datos = []
        datos.append(registro)
        with open(JSON_PATH, "w", encoding="utf-8") as f:
            json.dump(datos, f, indent=2, ensure_ascii=False)
        flash("Dato guardado en JSON.", "success")
        return redirect(url_for("formulario"))

    @app.get("/leer_json")
    def leer_json():
        datos = []
        if os.path.exists(JSON_PATH):
            with open(JSON_PATH, "r", encoding="utf-8") as f:
                datos = json.load(f)
        return render_template("resultado.html", datos=datos, tipo="JSON")

    # CSV
    @app.post("/guardar_csv")
    def guardar_csv():
        fila = [request.form.get("col1", ""), request.form.get("col2", "")]
        existe = os.path.exists(CSV_PATH)
        with open(CSV_PATH, "a", newline="", encoding="utf-8") as f:
            writer = csv.writer(f)
            if not existe:
                writer.writerow(["Col1", "Col2"])
            writer.writerow(fila)
        flash("Dato guardado en CSV.", "success")
        return redirect(url_for("formulario"))

    @app.get("/leer_csv")
    def leer_csv():
        registros = []
        if os.path.exists(CSV_PATH):
            with open(CSV_PATH, "r", encoding="utf-8") as f:
                reader = csv.DictReader(f)
                registros = list(reader)
        return render_template("resultado.html", datos=registros, tipo="CSV")

    # Usuarios (SQLAlchemy)
    @app.post("/guardar_usuario")
    def guardar_usuario():
        u = Usuario(
            nombre=request.form.get("nombre_sqlite", ""),
            correo=request.form.get("correo_sqlite", ""),
        )
        db.session.add(u)
        db.session.commit()
        flash("Usuario guardado en SQLite.", "success")
        return redirect(url_for("formulario"))

    @app.get("/listar_usuarios")
    def listar_usuarios():
        usuarios = Usuario.query.all()
        datos = [{"id": u.id, "nombre": u.nombre, "correo": u.correo} for u in usuarios]
        return render_template("resultado.html", datos=datos, tipo="SQLite")

    return app

# ===== Ejecutar =====
if __name__ == "__main__":
    app = create_app()
    app.run(debug=True)
