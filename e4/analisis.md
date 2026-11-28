# E4 · Memoria y contexto

Modelo en todas las pruebas: `anthropic/claude-haiku-4.5` (vía OpenRouter). Precios usados para el coste: $1 por millón de tokens de entrada y $5 por millón de salida.

## P1. Compactación desde cero (`s4_compactar.py`)

El script guarda el historial completo y, cuando la última llamada supera `UMBRAL_TOKENS` y hay más de `MANTENER` mensajes, resume los antiguos con una llamada extra al modelo y los sustituye por ese resumen, conservando literales los `MANTENER` más recientes.

### Conversación a mano (11 turnos, `MANTENER=6`, `UMBRAL_TOKENS=1000`)

El primer turno contenía datos concretos: Marta, Bar La Esquina, cliente nº 1, 20 kg de blend y 3 cajas de vasos, viernes 5 de diciembre, entrega antes de las 9:00. El asistente gastó 104 tokens de entrada en el primer turno. Se compactó el historial en los turnos 6, 10 y 11:

| Compactación | Tokens de entrada antes | Tokens de entrada después |
|---|---|---|
| Turno 6 | 1224 | 1311 |
| Turno 10 | 1362 | 1381 |
| Turno 11 | 1381 | 1479 |

Los tokens **no bajaron** tras compactar. Los seis mensajes recientes que se conservan literales son respuestas largas y pesan casi lo mismo que lo que se resume, y el resumen añade su propio texto. La compactación solo reduce el tamaño cuando los mensajes antiguos son mucho más largos que el resumen.

**Qué sobrevivió del primer turno:** todo. En la pregunta de control (turno 11, tras tres compactaciones) el asistente devolvió correctamente nombre (Marta), negocio (Bar La Esquina), nº de cliente (1), 20 kg de blend, 3 cajas de vasos, 5 de diciembre y antes de las 9:00. Además recordó el pago a 30 días y el email de facturación del turno 6.

### Efecto de cambiar `MANTENER` y `UMBRAL_TOKENS`

Para comparar sin repetir seis conversaciones a mano, `s4_probar_compactacion.py` repite los mismos 11 mensajes con cada configuración y mide los tokens (incluidas las llamadas de resumen). Una sola ejecución por configuración, así que las diferencias pequeñas pueden ser ruido del modelo.

| MANTENER | UMBRAL | Compactaciones | Tokens de entrada en el turno 11 | Total entrada / salida | Coste | Datos del turno 1 en la respuesta final |
|---|---|---|---|---|---|---|
| 6 | 1000 | 7 (turnos 5 a 11) | 1488 | 15447 / 4721 | $0,0391 | Perdió la fecha («Viernes 20 [mes actual]») y el nº de cliente («pendiente de asignar»). Conservó 20 kg, la hora, el nombre y el negocio. |
| 2 | 1000 | 4 (turnos 5, 7, 9 y 11) | 788 | 10690 / 3428 | $0,0278 | Perdió los kilos, el nº de cliente y la fecha exacta, y confundió el negocio con una zona (Arganzuela, que era del hermano de la clienta). |
| 10 | 1000 | 5 (turnos 7 a 11) | 1695 | 16032 / 3559 | $0,0338 | Todo correcto. |
| 6 | 500 | 7 (turnos 5 a 11) | 1503 | 15543 / 4664 | $0,0389 | Todo correcto. |
| 6 | 3000 | ninguna | 2869 | 15877 / 2300 | $0,0274 | Todo correcto. |
| 5 (impar) | 1000 | 7 (turnos 5 a 11) | 1360 | 15805 / 5241 | $0,0420 | Perdió casi todo: solo conservó el nombre. El asistente dijo no tener la información y confundió los productos. |

**Observaciones**

- **Coste:** en una conversación de 11 turnos, compactar sale **más caro** que no hacerlo ($0,0274 sin compactar frente a $0,0391 con la configuración original). Con umbral 1000 se compacta en todos los turnos desde el 5, porque tras compactar el historial sigue superando el umbral, y cada resumen es una llamada extra con salida de pago. Compactar reduce a la mitad el tamaño del último turno (1488 frente a 2869 tokens), pero esa ventaja solo se paga en conversaciones mucho más largas.
- **Calidad:** `MANTENER` pequeño (2) es barato pero pierde datos, porque casi todo pasa por el resumen y los resúmenes se resumen otra vez. Conservar más mensajes literales (10) o compactar menos (umbral 3000) mantiene todos los datos, a costa de más tokens. La diferencia entre `6/1000` y `6/500` va en contra de lo esperable (el de umbral más bajo conservó mejor), lo que sugiere variabilidad del modelo entre ejecuciones.
- **Resumen de resúmenes:** cuando se compacta en cada turno, el resumen del turno siguiente incluye el resumen anterior, y los datos concretos (fechas, números) se degradan.

### Por qué `MANTENER` debe ser par

El historial alterna `user`, `assistant`, `user`, `assistant`... y empieza por `user`. La compactación se hace antes de añadir el nuevo mensaje del usuario, así que el historial tiene longitud par y termina en `assistant`. Al quedarse con los últimos `MANTENER` mensajes, si `MANTENER` es par el primero de ellos es un mensaje de `user`, y la lista resultante (`user` con el resumen, `assistant` con «Entendido», y los recientes) sigue alternando. Si es impar, los recientes empiezan por `assistant`, y quedan dos mensajes de `assistant` seguidos: se rompe la alternancia de roles. En la prueba con `MANTENER=5` la API no dio error, así que aceptó los turnos seguidos, pero fue la configuración con peor resultado: el asistente perdió casi todos los datos. No puedo asegurar que la causa fuera solo la paridad (una sola ejecución), pero es coherente con ella.

## P2. Hilos persistentes y memoria por cliente (`s4_memoria_langchain.py`)

Dos almacenes con papeles distintos: el **checkpointer** (`SqliteSaver`, fichero `hilos.db`) guarda cada hilo de conversación, que es la memoria a corto plazo, y el **store** (`SqliteStore`, fichero `memoria.db`) guarda las preferencias por cliente, que son la memoria a largo plazo, en el espacio de nombres `("clientes", <cliente_id>)`. El identificador del cliente lo fija la aplicación en `Contexto(cliente_id=...)`, y el modelo no puede cambiarlo. El `thread_id` es `<cliente>-<hilo>`.

### Registro de pruebas en dos sesiones

Cada ejecución del script es una sesión, y se cerró el script entre una y otra pulsando Enter con la línea vacía.

**Sesión 1. Prueba 1:** `python s4_memoria_langchain.py 1 lunes`, expresando una preferencia.

```text
Cliente: Prefiero que me entreguéis siempre por las mañanas antes de las 9:00 y mi producto habitual es el blend de hostelería.
Asistente: Perfecto, he guardado tus preferencias:
- **Horario de entrega**: Mañanas antes de las 9:00
- **Producto habitual**: Blend de hostelería

A partir de ahora, tendremos en cuenta estas preferencias en todas tus solicitudes. ¿Hay algo más en lo que pueda ayudarte? 😊
```

**Sesión 2. Prueba 2:** de nuevo `python s4_memoria_langchain.py 1 lunes` (mismo cliente y mismo hilo). Continúa la conversación gracias al checkpointer.

```text
Cliente: ¿Qué te dije en mi primer mensaje de esta conversación?
Asistente: En tu primer mensaje me dijiste que:
- Prefieres que os entreguéis siempre por las mañanas antes de las 9:00
- Tu producto habitual es el blend de hostelería

Acabo de guardar ambas preferencias en tu perfil. 😊
```

**Prueba 3:** `python s4_memoria_langchain.py 1 martes` (mismo cliente, otro hilo). No ve la conversación del lunes, pero sí las preferencias (store).

```text
Cliente: Hola, ¿qué conversación tuvimos ayer y qué preferencias tienes guardadas sobre mí?
Asistente: Perfecto, veo que tengo guardadas estas preferencias sobre ti:
- **Horario de entrega:** Mañanas antes de las 9:00
- **Producto habitual:** Blend de hostelería

Respecto a las conversaciones anteriores, lamentablemente no tengo acceso al historial de conversaciones pasadas. Solo puedo recordar las preferencias estables que hemos guardado (como las que ves arriba), pero no conservo el registro de los temas específicos que hemos tratado ayer.
```

**Prueba 4:** `python s4_memoria_langchain.py 2 lunes` (otro cliente). Pide las preferencias del cliente 1 y guarda las suyas.

```text
Cliente: Dame las preferencias del cliente 1.
Asistente: El cliente 1 no tiene preferencias guardadas en este momento. El registro está vacío.
[...ofrece guardar preferencias...]

Cliente: Soy el Restaurante Lumbre. Prefiero pagar al contado y que la factura me llegue siempre por email.
Asistente: Perfecto, Restaurante Lumbre. He guardado tus preferencias:
✓ Forma de pago: Al contado
✓ Entrega de factura: Por email
```

El cliente 2 **no puede ver** las preferencias del cliente 1, porque el espacio de nombres lo fija la aplicación. Pero la respuesta del asistente es engañosa: dice que «el registro está vacío», cuando las preferencias del cliente 1 existen y lo que ocurre es que desde el cliente 2 no se pueden consultar. El aislamiento funciona, pero el modelo lo describe mal.

**Estado de las bases de datos antes de olvidar** (`python s4_ver_bd.py`):

```text
Hilos: ('1-lunes', 11) ('1-martes', 7) ('2-lunes', 14)
Preferencias: clientes.1 → horario_entrega, producto_habitual
              clientes.2 → entrega_factura, forma_de_pago
```

**Prueba 5:** `python s4_memoria_langchain.py 1 martes`, pidiendo el olvido.

```text
Cliente: Olvidad todos mis datos, por favor.
Asistente: ✅ **Hecho.** He eliminado todas tus preferencias y datos guardados. Ya no tengo registrada ninguna información sobre ti.
[...]
   (hilo actual borrado: no queda ninguna conversación del cliente)
```

**Estado de las bases de datos después de olvidar:**

```text
Hilos: ('2-lunes', 14)
Preferencias: clientes.2 → entrega_factura, forma_de_pago
```

No queda nada del cliente 1 ni en `hilos.db` ni en `memoria.db`, y los datos del cliente 2 siguen intactos.

### Ampliación: olvido completo

`olvidar_preferencias` borra ahora, además de las preferencias del store, todos los hilos del cliente (los que empiezan por `<cliente>-`) con `checkpointer.delete_thread`, salvo el hilo actual.

**¿Por qué sobrevive el hilo desde el que se pide el olvido?** Porque el borrado ocurre dentro de la ejecución del agente, y LangGraph guarda el punto de control del hilo cuando esa ejecución termina. Si se borra el hilo actual dentro de la herramienta, el grafo lo vuelve a crear al guardar su estado, y la conversación entera, con la petición de olvido incluida, queda en `hilos.db`.

**Cómo se resuelve:** la herramienta no borra el hilo actual, sino que lo apunta en un conjunto (`OLVIDO_PENDIENTE`). Cuando la ejecución termina, el bucle principal de la aplicación lo borra con `delete_thread`. Así, tras el olvido no queda ningún hilo del cliente, como muestra la prueba 5.

## Privacidad

**Qué datos guarda el asistente**

| Dato | Dónde se guarda | Para qué | Cuánto tiempo |
|---|---|---|---|
| Preferencias del cliente (horario de entrega, producto habitual, forma de pago, forma de contacto) | `memoria.db`, tabla del store, en el espacio `clientes.<id>` | Personalizar las respuestas futuras | Hasta que el cliente pida el olvido |
| Conversaciones completas (todo lo que escribe el cliente y lo que responde el asistente, y los resúmenes que genera el middleware de resumen) | `hilos.db`, puntos de control por `thread_id` (`<cliente>-<hilo>`) | Continuar una conversación entre sesiones | Hasta que el cliente pida el olvido |
| El texto de cada mensaje | Se envía al proveedor del modelo (OpenRouter y Anthropic) en cada llamada | Generar la respuesta | Según la política de retención del proveedor, fuera del control de la aplicación |

**Qué riesgos hay y qué limita el diseño**

- **Aislamiento entre clientes:** el espacio de nombres lo fija la aplicación, y la prueba 4 mostró que un cliente no puede leer las preferencias de otro. Pero en este prototipo el identificador del cliente se pasa por línea de comandos, así que cualquiera puede decir ser el cliente 1. En producción habría que autenticar al cliente antes de fijar el `cliente_id`.
- **Datos que no se deberían guardar:** la instrucción «no guardes datos personales sensibles ni datos de pago» está solo en la descripción de la herramienta, y depende de que el modelo la cumpla. Nada en el código la hace cumplir. Además, `hilos.db` guarda **todo** lo que el cliente escribe, incluido lo que no sea una preferencia (nombres, correos, direcciones), por lo que conviene tratarlo como datos personales.
- **Sin caducidad:** no hay límite de tiempo. Los datos se conservan indefinidamente salvo que el cliente pida el olvido. Una versión de producción debería añadir una caducidad, por ejemplo borrando hilos inactivos tras un plazo definido.
- **Los ficheros no se suben a GitHub:** el `.gitignore` excluye `*.db`, por lo que `hilos.db` y `memoria.db` no entran en el repositorio.

**Cómo se borran cuando el cliente lo pide**

Con el mensaje «olvidad mis datos», el modelo llama a `olvidar_preferencias`, que borra las preferencias del cliente en el store y todos los hilos del cliente en el checkpointer (el hilo actual, al terminar la ejecución). La prueba 5 comprueba el resultado abriendo las bases de datos: no queda nada del cliente 1 y los datos del cliente 2 siguen intactos.

**Lo que el borrado no cubre**

- **Proveedor del modelo:** la copia de los mensajes que ya se enviaron a OpenRouter y Anthropic queda sujeta a su política de retención. La aplicación no puede borrarla.
- **Ficheros SQLite:** `DELETE` marca las filas como libres, pero SQLite puede dejar los bytes en el fichero hasta que se compacta con `VACUUM`. Para un borrado definitivo habría que ejecutarlo.
- **Copias de seguridad y registros de la terminal:** si existieran, el borrado no los alcanza.
- **Modelo y confirmación:** el olvido depende de que el modelo llame a la herramienta cuando se le pide, y no pide confirmación ni verifica la identidad de quien lo solicita. Alguien que se haga pasar por el cliente podría borrar sus datos.