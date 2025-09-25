import os
import sqlite3
from app import Producto, ProductoDAO, InventarioService, init_db, DB_PATH

def test_crud_dao(tmp_path):
    db = tmp_path / "test.db"
    # override DB_PATH by env or context (use sqlite3 directly)
    con = sqlite3.connect(db)
    con.execute("CREATE TABLE productos (id INTEGER PRIMARY KEY, nombre TEXT, cantidad INTEGER, precio REAL);")
    con.commit()
    con.close()

    # Monkey-patch DAO to use this db path
    dao = ProductoDAO(str(db))
    p = Producto(10, "Tornillos 1"", 5, 0.5)
    dao.insertar(p)
    assert dao.obtener(10).nombre == "Tornillos 1""
    p.nombre = "Tornillos 1 pulgada"
    dao.actualizar(p)
    assert dao.obtener(10).nombre == "Tornillos 1 pulgada"
    dao.eliminar(10)
    assert dao.obtener(10) is None
