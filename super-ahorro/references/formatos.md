# Formatos de archivo

## boleta.json

```json
{
  "supermercado": "Wong",
  "fecha": "2026-11-28",
  "total_boleta": 27.00,
  "descuentos_globales": 0,
  "otros_cargos": 0,
  "redondeo": 0,
  "items": [
    {
      "n": 1,
      "descripcion_boleta": "LECHE GLORIA EVAP 390G",
      "producto": "Leche evaporada entera",
      "marca": "Gloria",
      "presentacion": "lata 390 g",
      "cantidad": 6,
      "unidad": "un",
      "precio_unitario": 4.50,
      "descuento": 0,
      "total": 27.00,
      "busqueda": "leche evaporada entera gloria 390g",
      "ean": null,
      "confianza": "alta"
    }
  ],
  "no_legible": ["línea 7: mancha sobre el nombre, total 6.90"]
}
```

- `total` de cada línea = `cantidad × precio_unitario − descuento` (tolerancia S/ 0.02).
- Suma de `total` − `descuentos_globales` + `otros_cargos` = `total_boleta` (tolerancia S/ 0.05; `redondeo` registra el redondeo impreso en la boleta, si lo hay).
- `otros_cargos`: bolsas plásticas, ICBPER u otros cobros que no son productos.
- `ean`: solo si el código de barras del producto aparece impreso en la boleta. Si está, el script busca primero por ese código.
- `marca`, `presentacion`: `null` cuando no se distinguen. Nunca rellenar por suposición.
- Sin datos personales: nada de nombre, documento, dirección, tarjeta, n° de boleta ni cajero.

## seleccion.json

```json
{
  "ubigeo": "150122",
  "items": {
    "1": {
      "metro":    {"sku": "39233660", "clase": "exacta"},
      "plazavea": {"sku": "11390023", "clase": "equivalente", "cantidad_tienda": 1, "nota": "1 sixpack = las 6 latas de la boleta"},
      "wong":     {"sku": "39214339", "clase": "alternativa", "nota": "reconstituida, no evaporada", "autorizado": false},
      "tottus":   {"sku": "129087940", "clase": "exacta"},
      "vivanda":  {"clase": "no_disponible"}
    }
  }
}
```

- Las claves de `items` son el `n` de la boleta.
- `sku` tiene que existir en `candidatos.json` para esa línea y tienda; si no, `cotizar` se detiene. Así no entra ningún precio que no se haya consultado.
- `clase`: `exacta`, `equivalente`, `alternativa`, `no_disponible`.
- `cantidad_tienda`: cuántas unidades de ese producto de la tienda equivalen a la línea de la boleta. Por defecto, la cantidad de la boleta. Un pack solo es `equivalente` si da un número entero de packs (6 latas = 1 sixpack); 3 latas contra un sixpack es `alternativa`.
- `autorizado: true` únicamente cuando el usuario aceptó esa alternativa.

## Cómo se calcula el veredicto

1. Una línea cuenta para una tienda si es `exacta`, `equivalente` o `alternativa` autorizada, y tiene precio y stock.
2. Cobertura de una tienda = líneas que cuentan ÷ líneas de la boleta.
3. Tiendas elegibles = cobertura ≥ 70 % (`--cobertura-min`).
4. Cesta comparable = líneas que cuentan en **todas** las tiendas elegibles.
5. Gana la tienda elegible con menor total sobre esa cesta. El ahorro se mide contra lo que el usuario pagó por esas mismas líneas, no contra el total de la boleta.
6. Si ninguna tienda es elegible, no hay ganador. Si el menor total es mayor o igual a lo pagado, el resultado es "ninguna tienda mejora la boleta".
