# Inventario (Flask + SQLite + POO + Colecciones)

Aplicación web mínima para gestionar inventario (ej. panadería/ferretería/librería).

## Tecnologías
- Flask 3
- SQLite (sin ORM, `sqlite3` estándar)
- POO (Producto, DAO, Servicio)
- Colecciones en memoria: `dict[int, Producto]` + índice secundario `dict[str, set[int]]`

## Ejecutar
```bash
pip install -r requirements.txt
python app.py
# abrir http://127.0.0.1:5000
```

## Estructura
- `app.py`: app Flask, modelos, DAO, servicio de inventario, rutas y templates.
- `templates/index.html`: UI con Bootstrap (CRUD + búsqueda).
- `inventario.db`: se crea automáticamente.

## POO + Colecciones
- `Producto`: dataclass con `id`, `nombre`, `cantidad`, `precio`.
- `ProductoDAO`: CRUD SQLite.
- `InventarioService`: cache en memoria con `dict` para acceso O(1) por ID y `dict[str, set[int]]` para búsqueda por nombre/prefijo.
  - Sincroniza cambios con SQLite.
  - Métodos: `crear`, `actualizar`, `eliminar`, `listar`, `obtener`, `buscar`.

## Endpoints
- `GET /` lista/busca productos + formularios CRUD.
- `POST /crear` crear producto.
- `POST /actualizar/<id>` actualizar nombre/cantidad/precio.
- `POST /eliminar/<id>` eliminar producto.
- `GET /api/productos` JSON de productos.

## Pruebas manuales
1. Añade un producto con ID único.
2. Cambia cantidad y precio desde la tabla.
3. Busca por prefijo (ej. "pan", "har").
4. Verifica inventario.db con `sqlite3 inventario.db 'select * from productos;'`.

## Licencia
MIT

## Despliegue (opcional)

### Docker
```bash
docker build -t flask-inventario .
docker run -p 8000:8000 flask-inventario
# abre http://localhost:8000
```

### Render.com
Incluye `render.yaml`. En Render, crea un servicio Web y usa:
- Build Command: `pip install -r requirements.txt && pip install gunicorn`
- Start Command: `gunicorn 'app:create_app()' --bind 0.0.0.0:10000`

## Diagrama de clases (PlantUML)
Archivo: `docs/class_diagram.puml`
Renderiza en https://www.planttext.com/

## Pruebas básicas
```bash
python -m pytest -q
```
