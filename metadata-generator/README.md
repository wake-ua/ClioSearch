# CSV Sample & Metadata Generator

Herramienta de línea de comandos para:

1. Generar una muestra reducida de un archivo CSV.
2. Generar metadatos a partir de un CSV de muestra utilizando la API de OpenAI.
3. Ejecutar ambos pasos de forma consecutiva.

Por defecto, el programa genera primero el sample y después crea los metadatos a partir de ese sample.

## Requisitos

- Python 3.10 o superior.
- Una clave de API de OpenAI para los modos `metadata` y `both`.

Las dependencias del proyecto se encuentran en `requirements.txt`:

```txt
pandas
numpy
scipy
scikit-learn
sentence-transformers
torch
transformers
einops
python-dotenv
openai
```

## Instalación

Se recomienda utilizar un entorno virtual.

```bash
python -m venv .venv
source .venv/bin/activate
```

En Windows:

```powershell
.venv\Scripts\activate
```

Instala las dependencias:

```bash
pip install -r requirements.txt
```

## Configuración de la API de OpenAI

Crea un archivo `.env` en el directorio `app/`, al mismo nivel que el archivo principal del programa:

```env
OPENAI_API_KEY=tu_clave_de_openai
```
```

La clave solamente es necesaria cuando se utiliza el modo `metadata` o `both`.

## Uso básico

La sintaxis general es:

```bash
python main.py INPUT_CSV [opciones]
```

Ejemplo:

```bash
python main.py datos.csv
```

Como el modo por defecto es `both`, este comando:

1. Genera un sample del archivo `datos.csv`.
2. Guarda el sample en el directorio `samples`.
3. Genera los metadatos a partir del sample.
4. Guarda el resultado en el directorio `metadata`.

## Modos disponibles

El argumento `--mode` permite elegir qué proceso ejecutar:

```text
sample    Genera solamente el sample.
metadata  Genera solamente los metadatos.
both      Genera el sample y después los metadatos.
```

El valor por defecto es `both`.

### Generar sample y metadatos

```bash
python main.py datos.csv --mode both
```

### Generar solamente el sample

```bash
python main.py datos.csv --mode sample
```

Este modo no necesita `OPENAI_API_KEY`.

El archivo generado tendrá un nombre similar a:

```text
samples/datos_sample_20260609_120000.csv
```

### Generar solamente los metadatos

```bash
python main.py samples/datos_sample_20260609_120000.csv --mode metadata
```

El modo `metadata` solamente acepta un CSV que sea un sample. El programa valida que el nombre del archivo contenga el patrón `_sample_`.

Por ejemplo, este comando producirá un error:

```bash
python main.py datos.csv --mode metadata
```

Para generar metadatos desde un CSV original, utiliza el modo `both`:

```bash
python main.py datos.csv --mode both
```

## Opciones

### `--mode`

Selecciona el proceso que se ejecutará.

```bash
--mode sample
--mode metadata
--mode both
```

Valor por defecto:

```text
both
```

### `--sample-output-dir`

Directorio en el que se guardará el sample.

```bash
python main.py datos.csv \
  --sample-output-dir samples
```

Valor por defecto:

```text
samples
```

### `--metadata-output-dir`

Directorio en el que se guardarán los metadatos.

```bash
python main.py datos.csv \
  --metadata-output-dir metadata
```

Valor por defecto:

```text
metadata
```

### `--max-rows`

Número máximo de filas que tendrá el sample.

```bash
python main.py datos.csv \
  --max-rows 50
```

Valor por defecto:

```text
20
```

El valor debe ser mayor que cero.

### `--method`

Método utilizado para seleccionar las filas del sample.

Valores disponibles:

```text
first_rows  Selecciona las primeras filas del CSV.
random      Selecciona filas aleatorias.
cluster     Selecciona filas utilizando clustering.
```

Ejemplo:

```bash
python main.py datos.csv \
  --method random
```

Valor por defecto:

```text
random
```

### `--sample-rows`

Número de filas del sample que se enviarán al modelo para generar los metadatos.

```bash
python main.py datos.csv \
  --sample-rows 20
```

Valor por defecto:

```text
20
```

El valor debe ser mayor que cero.

