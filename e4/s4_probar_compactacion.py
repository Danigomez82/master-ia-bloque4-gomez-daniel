"""Sesión 4, P1. Repite la misma conversación de 11 turnos con distintos MANTENER y
UMBRAL_TOKENS y mide tokens, coste y si sobreviven los datos del primer turno.

Uso:  python s4_probar_compactacion.py
Necesita s4_compactar.py en la misma carpeta."""
import sys

import s4_compactar as s4

MENSAJES = [
    "Hola, soy Marta del Bar La Esquina, cliente número 1. Necesito 20 kg de blend de hostelería y 3 cajas de vasos compostables para el viernes 5 de diciembre, con entrega antes de las 9:00.",
    "Además me gustaría saber qué diferencias hay entre el café de especialidad de Etiopía y el blend de hostelería, explícamelo con detalle: sabor, intensidad, precio por kilo y para qué tipo de local se recomienda cada uno.",
    "Cuéntame también qué opciones de descafeinado tenéis, y si compensa pedirlo en cajas grandes o es mejor ir pidiendo poco a poco según el consumo semanal de un bar con unas 60 consumiciones al día.",
    "Otra cosa: la cafetera de dos grupos gotea un poco por el grupo 1 desde el lunes. ¿Qué podría ser y qué debería revisar yo antes de que vaya un técnico? Dame los pasos con cierto detalle.",
    "Por cierto, mi hermano Luis tiene una cafetería en Arganzuela y quiere empezar a comprar con vosotros. ¿Qué condiciones de pago ofrecéis a un cliente nuevo y qué pedido mínimo tendría que hacer?",
    "Volviendo a lo mío: prefiero pagar a 30 días y que la factura llegue por email a compras@laesquina.es. Anótalo y dime cómo quedaría resumido mi pedido hasta ahora.",
    "Si el viernes no llegara el pedido, ¿a quién tendría que llamar y qué compromisos de plazo tenéis? Explícame bien el procedimiento, por favor.",
    "Ahora cuéntame algo sobre la molienda: ¿qué molienda recomendáis para espresso en un molino on-demand y cada cuánto hay que limpiar el molino para que no se atasque?",
    "Dime también cómo conservar el café una vez abierto el paquete de un kilo, cuánto dura con buen sabor y si recomendáis guardarlo en la nevera.",
    "¿Podrías hacerme una tabla en texto con los productos que te he pedido, las cantidades y el precio estimado aproximado de cada línea, aunque sea orientativo?",
    "Gracias. Antes de despedirme: ¿cuántos kilos de blend pedí, para qué día y con qué hora de entrega? ¿Y cuál era mi nombre, mi negocio y mi número de cliente?",
]
# Aviso: es una comprobación aproximada por texto. El nº de cliente (1) no se comprueba
# aquí porque es demasiado corto para buscarlo; léelo en la respuesta final.
DATOS = {"Marta": "marta", "Bar La Esquina": "la esquina",
         "20 kg": "20 kg", "5 de diciembre": "5 de dic", "9:00": "9:00"}
PRECIO_IN, PRECIO_OUT = 1.00, 5.00  # USD por millón de tokens (claude-haiku-4.5)

# (MANTENER, UMBRAL_TOKENS): la primera es la configuración original
CONFIGS = [(6, 1000), (2, 1000), (10, 1000), (6, 500), (6, 3000), (5, 1000)]

usos = {"in": 0, "out": 0}
_crear = s4.llm.messages.create


def _contar(*args, **kwargs):
    r = _crear(*args, **kwargs)
    usos["in"] += r.usage.input_tokens
    usos["out"] += r.usage.output_tokens
    return r


s4.llm.messages.create = _contar


def correr(mantener: int, umbral: int) -> None:
    s4.MANTENER = mantener
    usos["in"] = usos["out"] = 0
    historial: list[dict] = []
    tokens_historial = 0
    entradas, compactaciones, respuesta = [], [], ""
    print(f"\n=== MANTENER={mantener}  UMBRAL_TOKENS={umbral} ===")
    try:
        for i, texto in enumerate(MENSAJES, 1):
            if len(historial) > mantener and tokens_historial > umbral:
                historial = s4.compactar(historial)
                compactaciones.append(i)
            historial.append({"role": "user", "content": texto})
            r = s4.llm.messages.create(model=s4.MODELO, max_tokens=800, system=s4.SISTEMA,
                                       messages=historial)
            tokens_historial = r.usage.input_tokens + r.usage.output_tokens
            respuesta = "".join(b.text for b in r.content if b.type == "text")
            historial.append({"role": "assistant", "content": respuesta})
            entradas.append(r.usage.input_tokens)
    except Exception as e:  # p. ej. MANTENER impar rompe la alternancia de roles
        print(f"  ERROR en el turno {len(entradas) + 1}: {type(e).__name__}: {str(e)[:200]}")
        return
    coste = (usos["in"] * PRECIO_IN + usos["out"] * PRECIO_OUT) / 1_000_000
    low = respuesta.lower()
    vivos = [k for k, v in DATOS.items() if v in low]
    print(f"  tokens de entrada por turno: {entradas}")
    print(f"  compactaciones en los turnos: {compactaciones or 'ninguna'}")
    print(f"  total (incluye los resúmenes): {usos['in']} entrada / {usos['out']} salida "
          f"= ${coste:.4f}")
    print(f"  datos del turno 1 que aparecen en la respuesta final: {vivos}")
    print(f"  respuesta final: {respuesta[:350].replace(chr(10), ' ')}")


if __name__ == "__main__":
    for mantener, umbral in CONFIGS:
        correr(mantener, umbral)
