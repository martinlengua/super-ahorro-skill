# super-ahorro

Un skill para Claude, Codex y ChatGPT que toma tu boleta de supermercado y te dice cuánto te costaría hoy la misma compra en Wong, Metro, Plaza Vea, Tottus y Vivanda. Busca los mismos productos en cada tienda, compara solo lo comparable y te deja el carrito armado para que tú pagues.

El resultado es una página animada con el veredicto, la comparación producto por producto y los enlaces de carrito, más un resumen con todas las cifras y sus fuentes.

Hecho por [@martinenlasnubes](https://www.instagram.com/martinenlasnubes).

## Qué necesitas

- Un agente que pueda ejecutar código en tu computadora: [Claude Code](https://claude.com/claude-code), Claude Cowork, o Codex / la app de escritorio de ChatGPT.
- Python 3.9 o superior. No hay que instalar paquetes.
- Internet, para consultar los precios de las tiendas.
- Opcional: un navegador que el agente pueda manejar (por ejemplo la extensión Claude in Chrome), para armar el carrito en las tiendas que no lo permiten por enlace.

## Instalación

**Claude Code**

```bash
git clone https://github.com/martinlengua/super-ahorro-skill.git
cp -r super-ahorro-skill/super-ahorro ~/.claude/skills/
```

**Codex y ChatGPT (app de escritorio)**

Usan el mismo formato de skill; solo cambia la carpeta:

```bash
git clone https://github.com/martinlengua/super-ahorro-skill.git
mkdir -p ~/.agents/skills
cp -r super-ahorro-skill/super-ahorro ~/.agents/skills/
```

**Cualquier otro agente (opencode, Gemini CLI, Cursor…)**

Clona el repositorio y abre el agente dentro de la carpeta. El archivo [`AGENTS.md`](AGENTS.md) le indica qué leer y qué reglas seguir; no hay nada que instalar.

## Cómo se usa

Abre tu agente y escribe:

```
/super-ahorro
```

En Codex el skill se invoca con `$super-ahorro`. En cualquiera de ellos también sirve pedirlo con tus palabras: "compara mi boleta del súper".

**Lo primero que hace el skill es pedirte la boleta.** Le pasas una foto, una captura o el PDF que te envió la tienda, y tu distrito de entrega. No necesitas saber nada técnico. Si adjuntas la boleta desde el inicio, se salta la pregunta y empieza.

Sirve cualquier boleta donde se lean los productos y el total. Funciona mejor con una boleta reciente: si tiene meses, la diferencia contra lo que pagaste mezcla el cambio de tienda con la subida de precios.

## Qué hace

1. Te pide la boleta y tu distrito.
2. Lee cada producto, cantidad y precio, y comprueba que la suma coincida con el total impreso. Si no cuadra, no sigue.
3. Busca cada producto en las cinco tiendas y lo clasifica: coincidencia exacta, equivalente, alternativa o no disponible.
4. Calcula cuánto cuesta hoy la misma cesta en cada tienda y cuánto ahorras, en soles y en porcentaje.
5. Te pregunta en qué tienda quieres comprar y arma el carrito.
6. Genera `reporte.html` (la página animada) y `RESULTADOS.md` en `~/SuperAhorro/<fecha de la boleta>/`.

## Reglas con las que trabaja

- **No inventa precios.** Todo precio sale de una consulta hecha en ese momento, con su enlace y su hora.
- **No cambia productos por su cuenta.** Otra marca u otro tamaño se muestra como alternativa y no entra en el total si no lo autorizas.
- **No declara ganadora a una tienda por tener menos productos.** El veredicto se calcula solo sobre los productos que están en todas las tiendas comparadas, y las tiendas que encuentran menos del 70 % de tu boleta quedan fuera.
- **Si ninguna tienda mejora tu boleta, te lo dice.**
- **No paga ni confirma pedidos.** Deja el carrito listo; la dirección, el horario y el pago los pones tú.

## Qué puede hacer en cada tienda

Comprobado el 3 de diciembre de 2026, sin iniciar sesión en ninguna tienda.

| Tienda | Compara precios | Carrito |
|---|---|---|
| Metro | Sí, con stock y envío por distrito | Enlace directo, verificado automáticamente |
| Plaza Vea | Sí, con stock y envío por distrito | Enlace directo, verificado automáticamente |
| Wong | Sí; el stock no se puede confirmar sin tu sesión | Enlace directo. Wong pide iniciar sesión para comprar, así que el skill no puede verificarlo solo: ábrelo y revisa que estén todos los productos |
| Tottus | Sí | No hay enlace de carrito: lista con el enlace de cada producto |
| Vivanda | Sí | No hay enlace de carrito: lista con el enlace de cada producto |

El enlace de carrito agrega los productos al carrito que ya tengas en esa tienda. Los productos al peso entran en las fracciones que vende la tienda, así que el total del carrito puede diferir un poco del calculado.

## Privacidad

- Todo se queda en tu computadora: la boleta, los datos y el reporte.
- Lo que el skill guarda de tu boleta no incluye tu nombre, DNI, dirección, tarjeta, número de boleta ni el nombre del cajero.
- El reporte no contiene datos personales. Si vas a publicar la foto de tu boleta, el skill puede tapar esos datos antes (necesita Pillow: `pip install pillow`).
- No inicia sesión en ninguna tienda, no crea cuentas y no escribe contraseñas ni tarjetas.

## Límites

- Los precios son los publicados online en el momento de la consulta. En tienda física pueden ser distintos.
- Los totales no incluyen el costo de envío ni los descuentos que exigen tarjeta de la tienda; cuando la tienda los publica, se muestran aparte.
- Las marcas propias (Home Care, Bell's, Cuisine & Co, Tottus) solo existen en su cadena, así que una boleta con muchas de ellas tendrá pocos productos comparables.
- Frutas, verduras y carnes al peso se comparan como "equivalentes" cuando son la misma variedad; no son el mismo producto empacado.
- Probado de punta a punta en Claude Code sobre Linux. En Codex está comprobado que arranca y pide la boleta (ver abajo); el flujo completo no se ha corrido ahí.
- No sirve en el chat web de ChatGPT ni en Claude.ai tal cual: ahí el código corre en un entorno sin salida a internet y no puede consultar las tiendas. Necesitas un agente que ejecute código en tu computadora.
- Las tiendas pueden cambiar su web en cualquier momento. Lo que se comprobó de cada una y cómo se consulta está en [`super-ahorro/references/plataformas.md`](super-ahorro/references/plataformas.md).

## Uso responsable

Está pensado para uso personal: una boleta, una consulta por producto y tienda, con pausas entre pedidos. Se identifica con su propio nombre, no se hace pasar por un navegador y se detiene ante cualquier bloqueo o CAPTCHA. No es una herramienta para vigilar precios en masa ni para republicar catálogos.
