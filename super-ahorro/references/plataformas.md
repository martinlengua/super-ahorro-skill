# Las cinco tiendas: qué se comprobó y cómo se consulta

Todo lo de esta página se comprobó el 3 de diciembre de 2026 desde Lima, sin iniciar sesión en ninguna tienda. Las webs cambian: si algo deja de coincidir, creerle a lo que se observa hoy y actualizar esta página.

## Resumen

| | Wong | Metro | Plaza Vea | Tottus | Vivanda |
|---|---|---|---|---|---|
| Empresa | Cencosud | Cencosud | Supermercados Peruanos | Falabella | Supermercados Peruanos |
| Plataforma | VTEX | VTEX | VTEX | Falabella.com | propia (Next.js) |
| Cómo busca el script | catálogo público JSON | catálogo público JSON | catálogo público JSON | página de búsqueda (datos incrustados) | página de búsqueda (datos incrustados) |
| Precio y stock sin sesión | precio sí; stock no confirmable | sí | sí | precio sí; stock no publicado | sí |
| Código de barras (EAN) | sí | sí | sí | no | casi nunca |
| Búsqueda por EAN | sí | sí | sí | no | no |
| Agregar al carrito sin sesión | no: pide iniciar sesión | sí | sí | sí, en el navegador | no: pide correo |
| Enlace que arma el carrito | funciona según el usuario; el script no puede verificarlo | sí, verificado | sí, verificado | no se encontró | no se encontró |
| Costo de envío consultable | no | sí (simulación) | sí (simulación) | no | no |

## Direcciones de consulta

- Wong, Metro, Plaza Vea: `https://<tienda>/api/catalog_system/pub/products/search?ft=<texto>&_from=0&_to=7`
  Búsqueda por código de barras: `?fq=alternateIds_Ean:<ean>`
- Tottus: `https://www.tottus.com.pe/tottus-pe/buscar?Ntt=<texto>` (los resultados están en el bloque `__NEXT_DATA__`)
- Vivanda: `https://www.vivanda.com.pe/search/<texto>` (el buscador exige que estén todas las palabras; con consultas largas devuelve poco)
- Simulación de carrito (Metro, Plaza Vea): `POST https://<tienda>/api/checkout/pub/orderForms/simulation?sc=1` con productos, `country: "PER"` y `postalCode: <ubigeo>`
- Enlace de carrito (Metro, Plaza Vea): `https://<tienda>/checkout/cart/add?sku=<id>&qty=<n>&seller=1&sku=<id>&qty=<n>&seller=1&sc=1`

## Precios: qué significa cada uno

- VTEX (Wong, Metro, Plaza Vea): `Price` es el precio online vigente; `ListPrice` el precio regular. Los descuentos con tarjeta de la tienda (Tarjeta Cencosud, Tarjeta oh!) no están en `Price`; cuando la tienda los publica como promoción, el script los copia en `promos_condicionadas`.
- Tottus: `internetPrice` es el precio online; `normalPrice` el regular; `cmrPrice` el precio con tarjeta CMR (va a `promos_condicionadas`).
- Vivanda: `PROMOTIONAL_GENERAL` es el precio online; `REGULAR` el regular.
- Código de barras: si coincide, es el mismo producto. Si no coincide, no prueba nada: en la prueba el mismo aceite tenía un EAN distinto en cada cadena.
- Productos al peso en VTEX: el precio es por la unidad de medida (`kg`) y el carrito se arma en múltiplos de `multiplicador`.

## Ubicación

Las tiendas VTEX usan el ubigeo del distrito como código postal. Comprobado en la simulación de carrito: con `150122` Metro y Plaza Vea devuelven modalidades de entrega; con un código postal que no sea ubigeo, rechazan el producto.

| Distrito | Ubigeo | | Distrito | Ubigeo |
|---|---|---|---|---|
| Lima (Cercado) | 150101 | | San Borja | 150130 |
| Barranco | 150104 | | San Isidro | 150131 |
| Jesús María | 150113 | | San Juan de Lurigancho | 150132 |
| La Molina | 150114 | | San Miguel | 150136 |
| Lince | 150116 | | Santiago de Surco | 150140 |
| Los Olivos | 150117 | | Surquillo | 150141 |
| Magdalena del Mar | 150120 | | Callao | 070101 |
| Pueblo Libre | 150121 | | Arequipa | 040101 |
| Miraflores | 150122 | | Trujillo | 130101 |

Tottus y Vivanda muestran precios sin pedir ubicación; no se comprobó si cambian por zona.

## Carrito: detalle de lo comprobado

- **Metro y Plaza Vea.** El enlace `cart/add` se abrió en sesiones nuevas sin cookies y el carrito resultante tenía los productos y cantidades pedidos. En Metro además se abrió en Chrome y mostró el carrito completo. El enlace no guarda un carrito en el servidor: lo vuelve a armar en el navegador de quien lo abre, por eso funciona en cualquier dispositivo y por eso se suma a lo que esa persona ya tenga en su carrito.
- **Compartir un carrito ya creado** con `?orderFormId=<id>`: probado sin navegador en una sesión sin cookies, no trasladó los productos. No se probó en un navegador. No usar mientras no se compruebe.
- **Wong.** Al pulsar "Agregar" sin sesión aparece "Inicia sesión para acceder a tus direcciones", y la simulación de carrito responde "sin inventario" aunque el catálogo muestre precio. Por eso el script no puede verificar el enlace `cart/add`. Aun así, el usuario abrió un enlace de 20 productos el 3/12/2026 y confirmó que funcionó. No se comprobó de forma independiente cuántos productos cargó ni si hace falta tener la sesión iniciada: pedir siempre al usuario que confirme el contenido.
- **Vivanda.** Al pulsar "Agregar" pide el correo y aceptar la política de datos. No se continuó.
- **Tottus.** "Agregar al Carro" funciona sin sesión y el contador del carrito sube. No se encontró un enlace que arme o comparta el carrito.

## Términos de uso y buenas prácticas

Lo leído en los términos publicados (3/12/2026):

- **Tottus**: autoriza usar el sitio para visitar, comparar y comprar; prohíbe reproducir o explotar el contenido sin permiso escrito.
- **Metro**: su política antifraude lista el "comportamiento automatizado o uso de bots no autorizados" como causal de suspensión de cuentas.
- **Wong**: el texto no se pudo leer (la página lo carga dinámicamente); el documento de Metro menciona a Wong.pe como parte del mismo registro.
- **Plaza Vea, Vivanda**: sus términos no mencionan automatización ni reproducción de contenido.
- Ninguna tiene API pública ni programa para desarrolladores documentado (sin evidencia; no se revisaron portales corporativos).
- `robots.txt` de las cinco excluye las rutas de checkout y cuenta para rastreadores; Vivanda excluye además `/api/`, por eso el script lee su página de búsqueda y no su API.

Cómo se traduce eso en el skill:

- Uso personal: una boleta, una consulta por producto y tienda, con pausa entre pedidos. No es para vigilar precios en masa ni para republicar catálogos.
- El script se identifica con su propio nombre; no se disfraza de navegador.
- Nunca inicia sesión, nunca crea cuentas, nunca toca el pago.
- Ante 401, 403, 429 o CAPTCHA se detiene.
- Para publicar resultados (un reel, por ejemplo), citar la tienda, la fecha y la hora de consulta, y mostrar solo los productos de la propia compra.
