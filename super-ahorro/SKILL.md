---
name: super-ahorro
description: Compara una boleta de supermercado peruana contra los precios online de Wong, Metro, Plaza Vea, Tottus y Vivanda. A partir de la foto de la boleta, extrae los productos, busca los mismos productos en cada tienda, calcula cuánto habría costado la misma compra y cuánto se ahorra, y arma un carrito listo para pagar (enlace directo en Metro y Plaza Vea). Úsalo cuando el usuario adjunte o mencione una boleta, ticket o compra de supermercado, pregunte dónde le sale más barato el súper, quiera comparar precios entre supermercados de Perú o repetir su compra online.
---

# Súper Ahorro: tu boleta contra los cinco supermercados

Responde en español simple, sin jerga técnica. El usuario solo adjunta la foto y pide comparar; todo lo demás lo haces tú.

Carpeta de trabajo del usuario (nunca dentro de la carpeta del skill):

```
~/SuperAhorro/<fecha-de-la-boleta>/
  boleta.json        lo extraído de la foto
  candidatos.json    lo que devolvió cada tienda      candidatos.md  (lo mismo, legible)
  seleccion.json     qué producto de cada tienda corresponde a cada línea
  comparacion.json   totales                          RESULTADOS.md · reporte.html
  carrito-<tienda>.json
```

El motor es `scripts/super.py` (Python 3.9+, solo biblioteca estándar). En lo que sigue, `SUPER` = `python3 <carpeta-del-skill>/scripts/super.py`.

## Reglas inquebrantables

- **No inventar.** Todo precio sale de una consulta hecha en esta sesión; todo dato de la boleta sale de la foto. Lo que no se lee va a `no_legible`, no se completa por intuición.
- **No sustituir sin permiso.** Un producto distinto (otra marca, otro tamaño) es `alternativa` y no entra en los totales salvo que el usuario lo autorice línea por línea.
- **No declarar ganador por tener menos productos.** El veredicto sale solo de la cesta comparable que calcula `cotizar`.
- **No pagar ni confirmar pedidos.** El trabajo termina con el carrito armado. Tampoco escribir contraseñas, tarjetas, DNI ni direcciones en ningún sitio, ni aceptar términos por el usuario.
- **No evadir controles.** Si una tienda responde 403/429, muestra CAPTCHA o pide iniciar sesión, parar ahí y decirlo. Nunca cambiar el identificador del script por el de un navegador, ni reintentar en bucle.
- **Privacidad.** `boleta.json` no lleva nombre, DNI/RUC del cliente, dirección, n° de tarjeta, n° de boleta ni nombre del cajero. Si el usuario va a publicar la foto, ofrecer taparla (paso 7).
- **Lista no es carrito.** Decir siempre cuál de las dos cosas se está entregando.

## 0. Pedir la boleta

Si el usuario invoca el skill (`/super-ahorro`, "compara mi boleta", "dónde me sale más barato el súper") y no hay ninguna boleta en la conversación, lo primero es pedirla. No buscar precios ni preguntar nada más antes. Decir, en una sola respuesta corta:

> Pásame tu boleta de supermercado: una foto, una captura o el PDF que te envió la tienda. Si puedes, dime también tu distrito de entrega. Con eso te digo cuánto te costaría hoy la misma compra en Wong, Metro, Plaza Vea, Tottus y Vivanda, y te dejo el carrito armado.

Sirve cualquier boleta donde se lean los productos y el total. Si la foto está cortada, borrosa o le falta el total, pedir otra en vez de adivinar. Si el usuario no tiene boleta pero sí una lista de compras, se puede comparar la lista entre tiendas, avisando que sin boleta no hay "lo que pagaste" contra qué medir el ahorro.

## 1. Leer la boleta

Mirar la foto con calma (ampliar si hace falta) y escribir `boleta.json` con el formato de [references/formatos.md](references/formatos.md). Por cada línea: descripción tal como está impresa, producto, marca, presentación, cantidad, precio unitario, descuento y total. Los descuentos suelen venir en una línea aparte debajo del producto: se registran en `descuento` de esa línea. Productos al peso: `cantidad` es el peso y `unidad` es `kg`.

La boleta puede llegar como foto o como PDF (las compras online lo envían así). En las boletas de Metro y Wong la línea de peso o cantidad (`0,926 KG X 24.89`, `2 X 4.90`) va **antes** del producto al que pertenece.

Si la boleta imprime el código de barras de cada producto, usarlo antes de interpretar abreviaturas: `SUPER buscar --tienda <tienda de la boleta> --ean <código>` devuelve el nombre completo. Copiar el código al campo `ean`. Un código que no aparece en el catálogo no invalida la línea; se busca por texto y se baja la `confianza`.

Las boletas abrevian (`LECH GLOR EVAP 390G`). Expandir solo lo evidente; si la marca o el tamaño no se distinguen, dejarlos en `null` y poner `confianza: "baja"`. Preparar en `busqueda` el texto que uno escribiría en el buscador de la tienda.

Después:

```
SUPER validar ~/SuperAhorro/<fecha>/boleta.json
```

Si no cuadra con el total impreso, volver a mirar la foto: casi siempre es una línea saltada, un descuento sin registrar o un dígito mal leído. No seguir hasta que cuadre, o hasta haberle dicho al usuario exactamente qué línea no se pudo leer y cuánto falta.

Mostrar al usuario la tabla extraída y pedirle el distrito de entrega (ubigeos frecuentes en [references/plataformas.md](references/plataformas.md)). Si no responde, usar Miraflores `150122` y decirlo.

## 2. Buscar en las cinco tiendas

```
SUPER candidatos ~/SuperAhorro/<fecha>/boleta.json --out ~/SuperAhorro/<fecha>
```

Tarda cerca de un minuto por cada 10 productos. Si el script no tiene salida a internet (pasa en algunos entornos), decirlo y usar el navegador del usuario o la búsqueda web para consultar las mismas páginas; los enlaces de búsqueda están en `references/plataformas.md`.

## 3. Decidir las coincidencias

Leer `candidatos.md` y escribir `seleccion.json`. Para cada línea y tienda, elegir un `sku` de los candidatos y clasificarlo:

| Clase | Cuándo |
|---|---|
| `exacta` | Misma marca, variedad, presentación y tamaño. Mismo código de barras (EAN) lo confirma. |
| `equivalente` | Mismo producto y marca con una diferencia que no cambia el contenido: empaque distinto, o un pack que suma exactamente lo mismo (6 latas sueltas vs. sixpack). Explicar en `nota`. |
| `alternativa` | Otra marca, otro tamaño u otra variedad (evaporada vs. reconstituida, 450 g vs. 500 g). No se suma. |
| `no_disponible` | No está, no tiene stock o no tiene precio. |

El `puntaje` de la tabla solo ordena; no decide. Ojo con las variedades que se parecen en el nombre (light, sin lactosa, "reconstituida", añejo, combos "+"). Si ningún candidato sirve, probar otra redacción con `SUPER buscar --tienda <t> --q "..."`, corregir `busqueda` en la boleta y volver a correr `candidatos`. Si la boleta no permite saber la variedad, preguntar al usuario en vez de adivinar.

`cantidad_tienda` solo se indica cuando difiere de la boleta (por ejemplo 1 sixpack en lugar de 6 latas).

## 4. Cotizar

```
SUPER cotizar ~/SuperAhorro/<fecha> --ubigeo 150122
```

Genera `RESULTADOS.md` y `reporte.html`. En Metro y Plaza Vea además confirma precio y stock con la simulación de carrito de la propia tienda y obtiene el costo de envío.

Presentar al usuario, en este orden: lo que pagó, el veredicto de la cesta comparable (cuántos productos incluye y cuáles quedaron fuera), la tabla por tienda con el porcentaje de productos encontrados, y las alternativas disponibles por si quiere autorizarlas. Decir siempre la fecha y hora de consulta, que son precios online (la tienda física puede diferir) y que no incluyen descuentos con tarjeta de la tienda ni envío. Si ninguna tienda mejora la boleta, decirlo tal cual.

Si la boleta tiene más de un mes, avisarlo antes de dar cifras: lo pagado es de entonces y los precios son de hoy, así que "ahorro" y "sobrecosto" incluyen la variación de precios en el tiempo. En ese caso el dato limpio es la comparación entre tiendas a precios de hoy (`cesta_comparable.totales`).

Una tienda puede tener el producto en catálogo y aun así no poder entregarlo en el distrito; `cotizar` lo marca como no disponible con el motivo. Mencionarlo, porque el usuario verá el producto en la web.

Si el usuario autoriza una alternativa, poner `"autorizado": true` en esa línea de `seleccion.json` y volver a cotizar.

## 5. El usuario elige la tienda

Preguntar en cuál quiere comprar. No armar ningún carrito antes de su respuesta.

## 6. Armar el carrito

```
SUPER carrito ~/SuperAhorro/<fecha> --tienda metro
```

Qué se puede entregar en cada tienda (comprobado el 3/12/2026, detalle en `references/plataformas.md`):

| Tienda | Qué se entrega |
|---|---|
| Metro, Plaza Vea | **Carrito funcional por enlace.** El script abre el enlace en una sesión limpia y comprueba productos y cantidades (`tipo_entrega: carrito_funcional`). Entregar el enlace solo si la verificación no reporta diferencias. |
| Tottus | El carrito vive en el navegador de quien lo arma. Con un navegador que el agente pueda manejar (por ejemplo Claude in Chrome) y permiso del usuario: abrir cada enlace de producto, pulsar "Agregar al Carro", ajustar la cantidad y al final leer el carrito para comprobarlo. Sin navegador: entregar la lista de enlaces y decir que es una lista. |
| Wong | El sitio pide iniciar sesión antes de agregar, así que el script no puede verificar el enlace (`tipo_entrega: enlace_no_verificado`). Entregar el enlace diciendo eso y pedirle al usuario que lo abra y confirme qué cargó. Un usuario confirmó el 3/12/2026 que un enlace de 20 productos le funcionó. |
| Vivanda | Pide el correo antes de agregar. El usuario se identifica por su cuenta; recién entonces se pueden agregar los productos desde su navegador. Sin eso: lista de enlaces. |

Cada vez que se corre `carrito`, `reporte.html` se regenera con una tarjeta por tienda: botón "Abrir carrito", estado (verificado, "inicia sesión primero" o solo lista) y la lista de productos. Correr `carrito` para todas las tiendas que el usuario quiera ver en la página. La página es para compartir: no lleva textos dirigidos a una persona concreta ni datos de quien hizo la consulta.

Al entregar un enlace de carrito, dar siempre el enlace completo en el chat además de la página, y avisar que agrega los productos al carrito que el usuario ya tenga, que la dirección, el horario y el pago los pone él, y que el precio final puede cambiar al elegir la entrega.

## 7. Material para compartir (opcional)

Si el usuario va a publicar la boleta, tapar los datos personales antes:

```
SUPER redactar foto.jpg foto-publica.jpg --cajas 0.05,0.10,0.95,0.16 0.05,0.88,0.95,0.93
```

Cada caja es `x0,y0,x1,y1` en fracciones del ancho y alto. Tapar: nombre y documento del cliente, dirección, últimos dígitos de tarjeta, código de autorización, n° de boleta y de caja, nombre del cajero, códigos QR y de barras. Mirar el resultado antes de darlo por bueno. Requiere Pillow; si no está, pedirle al usuario que tape la foto a mano.

`reporte.html` se abre en cualquier navegador, no necesita internet ni contiene datos personales. Está animado (la boleta se imprime, las cifras cuentan, las barras compiten); el botón "Repetir animación" la reinicia para grabar pantalla.

## Cuando algo falla

| Síntoma | Qué hacer |
|---|---|
| `validar` dice que no cuadra | Releer la foto. No forzar la suma. |
| Una tienda devuelve 0 candidatos en todo | Puede haber cambiado su web. Probar `buscar` con un producto común; si sigue en cero, reportar esa tienda como "no consultada", no como "no disponible". |
| 403, 429 o CAPTCHA | Parar con esa tienda y decirlo. No evadir. |
| El carrito reporta diferencias | No entregar el enlace como carrito. Decir qué producto falló (stock, zona de reparto) y ofrecer quitarlo o cambiar de tienda. |
| Precio de catálogo distinto al del carrito | `cotizar` usa el del carrito y lo anota en Avisos; mencionarlo. |
