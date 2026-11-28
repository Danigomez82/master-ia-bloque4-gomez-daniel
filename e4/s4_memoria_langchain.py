"""Sesión 4. Memoria persistente con LangChain: hilos (corto plazo) y preferencias (largo plazo).

Uso:  python s4_memoria_langchain.py <cliente_id> <hilo>
      p. ej. "python s4_memoria_langchain.py 1 lunes" y después "... 1 martes"."""
import os
import sqlite3
import sys
from dataclasses import dataclass

from dotenv import load_dotenv
from langchain.agents import create_agent
from langchain.agents.middleware import SummarizationMiddleware
from langchain.tools import ToolRuntime, tool
from langgraph.checkpoint.sqlite import SqliteSaver
from langgraph.store.sqlite import SqliteStore

load_dotenv()
MODELO = f"anthropic:{os.environ['ANTHROPIC_MODEL']}"


@dataclass
class Contexto:
    cliente_id: str  # lo fija la aplicación tras identificar al cliente; el modelo no puede cambiarlo


def _espacio(runtime: ToolRuntime[Contexto]) -> tuple[str, str]:
    return ("clientes", runtime.context.cliente_id)  # namespace: aísla la memoria de cada cliente


@tool
def recordar_preferencia(clave: str, valor: str, runtime: ToolRuntime[Contexto]) -> str:
    """Guarda una preferencia estable del cliente (horario de entrega, producto habitual,
    forma de contacto). No guardes datos personales sensibles ni datos de pago."""
    runtime.store.put(_espacio(runtime), clave, {"valor": valor})
    return f"Preferencia '{clave}' guardada."


@tool
def ver_preferencias(runtime: ToolRuntime[Contexto]) -> dict:
    """Devuelve las preferencias guardadas del cliente actual."""
    return {item.key: item.value["valor"] for item in runtime.store.search(_espacio(runtime))}


# Clientes cuyo hilo actual hay que borrar cuando termine la ejecución en curso (ver main)
OLVIDO_PENDIENTE: set[str] = set()


def _hilos_de(cliente_id: str) -> set[str]:
    """Todos los hilos guardados del cliente (thread_id = '<cliente>-<hilo>')."""
    prefijo = f"{cliente_id}-"
    ids = {c.config["configurable"]["thread_id"] for c in checkpointer.list(None)}
    return {t for t in ids if t.startswith(prefijo)}


@tool
def olvidar_preferencias(runtime: ToolRuntime[Contexto]) -> str:
    """Borra todos los datos del cliente actual: sus preferencias y sus conversaciones.
    Úsala si el cliente lo solicita."""
    for item in runtime.store.search(_espacio(runtime)):
        runtime.store.delete(_espacio(runtime), item.key)
    actual = runtime.config["configurable"]["thread_id"]
    for hilo in _hilos_de(runtime.context.cliente_id) - {actual}:
        checkpointer.delete_thread(hilo)  # los hilos del cliente en otras conversaciones
    # El hilo actual NO se puede borrar aquí: el grafo guarda su estado al terminar la
    # ejecución y lo recrearía. Se marca y lo borra la aplicación cuando acabe (ver main).
    OLVIDO_PENDIENTE.add(actual)
    return "Preferencias y conversaciones del cliente eliminadas."


SISTEMA = """Eres el asistente comercial de Tostadero Retiro.
Al empezar cada conversación consulta ver_preferencias y tenlas en cuenta.
Cuando el cliente exprese una preferencia estable, guárdala con recordar_preferencia.
Si pide que olvides sus datos, usa olvidar_preferencias y confírmalo."""

# Dos almacenes distintos: hilos de conversación y memoria a largo plazo
checkpointer = SqliteSaver(sqlite3.connect("hilos.db", check_same_thread=False))
store = SqliteStore(sqlite3.connect("memoria.db", check_same_thread=False, isolation_level=None))
store.setup()

agente = create_agent(
    model=MODELO,
    tools=[recordar_preferencia, ver_preferencias, olvidar_preferencias],
    system_prompt=SISTEMA,
    context_schema=Contexto,
    checkpointer=checkpointer,
    store=store,
    middleware=[SummarizationMiddleware(model=MODELO, trigger=("tokens", 3000),
                                        keep=("messages", 10))],
)

if __name__ == "__main__":
    cliente_id, hilo = sys.argv[1], sys.argv[2]
    config = {"configurable": {"thread_id": f"{cliente_id}-{hilo}"}}
    while texto := input("Cliente: ").strip():
        estado = agente.invoke({"messages": [{"role": "user", "content": texto}]},
                               config, context=Contexto(cliente_id=cliente_id))
        print("Asistente:", estado["messages"][-1].text)
        hilo_actual = config["configurable"]["thread_id"]
        if hilo_actual in OLVIDO_PENDIENTE:  # la ejecución ya terminó: ahora sí se puede borrar
            checkpointer.delete_thread(hilo_actual)
            OLVIDO_PENDIENTE.discard(hilo_actual)
            print("   (hilo actual borrado: no queda ninguna conversación del cliente)")
