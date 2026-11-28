"""Sesión 4, P2. Muestra qué hay guardado en hilos.db (conversaciones) y memoria.db (preferencias).

Uso:  python s4_ver_bd.py      (en la carpeta donde están hilos.db y memoria.db)"""
import sqlite3


def mostrar(titulo: str, bd: str, sql: str) -> None:
    print(f"\n== {titulo} ({bd}) ==")
    try:
        filas = sqlite3.connect(bd).execute(sql).fetchall()
    except sqlite3.Error as e:
        print(f"   (no se pudo leer: {e})")
        return
    for fila in filas:
        print("  ", fila)
    if not filas:
        print("   (vacío)")


mostrar("Hilos: thread_id y nº de puntos de control", "hilos.db",
        "SELECT thread_id, COUNT(*) FROM checkpoints GROUP BY thread_id ORDER BY thread_id")
mostrar("Preferencias: cliente, clave y valor", "memoria.db",
        "SELECT prefix, key, value FROM store ORDER BY prefix, key")
