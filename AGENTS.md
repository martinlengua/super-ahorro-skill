# AGENTS.md

Este repositorio contiene **super-ahorro**, un skill que compara una boleta de supermercado peruana contra los precios online de Wong, Metro, Plaza Vea, Tottus y Vivanda, y deja el carrito armado.

Este archivo es para agentes que no cargan skills por su cuenta o que abren el repositorio directamente (Codex, ChatGPT, opencode, Gemini CLI, Cursor y similares). Si tu agente ya cargó `super-ahorro/SKILL.md` como skill, no necesitas nada de aquí.

## Qué hacer cuando el usuario pide comparar su compra

Frases típicas: "compara mi boleta", "dónde me sale más barato el súper", "super-ahorro", o adjunta una boleta de supermercado.

1. Lee **completo** [`super-ahorro/SKILL.md`](super-ahorro/SKILL.md) y síguelo paso a paso. Es la única fuente de instrucciones; no improvises el flujo.
2. **Si no hay boleta en la conversación, pídela primero** (foto, captura o PDF) junto con el distrito de entrega. No busques precios antes.
3. El motor es `super-ahorro/scripts/super.py` (Python 3.9+, sin paquetes que instalar). Donde el skill dice `SUPER`, usa `python3 super-ahorro/scripts/super.py`.
4. Guarda el trabajo del usuario en `~/SuperAhorro/<fecha-de-la-boleta>/`, nunca dentro de este repositorio.
5. Los formatos de archivo están en `super-ahorro/references/formatos.md` y lo comprobado de cada tienda en `super-ahorro/references/plataformas.md`.

## Qué necesita tu entorno

- Poder ver imágenes o leer PDF (para la boleta).
- Ejecutar Python con salida a internet hacia las webs de las tiendas. Si tu entorno bloquea la red, pide permiso al usuario para habilitarla; si no se puede, dilo y usa tu herramienta de navegación web sobre las mismas páginas, como indica el paso 2 del skill.
- Opcional: un navegador que puedas manejar, para las tiendas sin enlace de carrito. Donde el skill menciona "Claude in Chrome", usa el equivalente de tu agente; si no tienes, entrega la lista de enlaces y di que es una lista.

## Reglas que no se negocian

- No inventes precios ni datos de la boleta. Todo precio sale de una consulta hecha en esta sesión.
- No sustituyas productos sin permiso del usuario.
- No declares ganadora a una tienda por tener menos productos; usa solo el veredicto que calcula `cotizar`.
- No pagues, no confirmes pedidos, no inicies sesión ni escribas contraseñas, tarjetas, DNI o direcciones.
- No evadas CAPTCHA ni bloqueos (403/429), y no cambies el identificador del script por el de un navegador.
- No guardes datos personales de la boleta. Distingue siempre una lista de enlaces de un carrito funcional.

## Si vas a modificar el código

- `super.py` usa solo la biblioteca estándar; no agregues dependencias (Pillow es opcional y solo para tapar datos en la foto).
- No hay pruebas automáticas. Comprueba un cambio con `python3 super-ahorro/scripts/super.py buscar --tienda metro --q "leche gloria"`, que hace una consulta real.
- Mantén las pausas entre consultas y el identificador propio del script.
