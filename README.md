# Proyecto TPM: Monitor de Coyuntura y Proyección a 24 Meses

## Descripción del Proyecto
Este proyecto analiza y proyecta la Tasa de Política Monetaria (TPM) del Banco Central de Chile a 24 meses. Compara dos modelos: una regla de Taylor para una economía abierta y un modelo ARIMA, ambos evaluados fuera de muestra contra un benchmark ingenuo. Las series se descargan automáticamente desde las APIs del Banco Central de Chile (BCCh) y de FRED, se guardan en una base SQLite y desde ahí se generan el análisis, los modelos y el dashboard.

Pregunta de investigación: "¿Cuál es la trayectoria proyectada para la TPM a un horizonte de 24 meses estimada mediante indicadores macroeconómicos que permitan explicar el movimiento de la variable?"

## Integrantes
* Sebastián Rozas
* Natalia Luco
* Sofía Vergara

## Estructura del Repositorio
```text
DreamTeamUDP/
├── data/                          # Base SQLite coyuntura.db (se genera, no se sube)
├── notebooks/
│   ├── 01_analisis_coyuntura.ipynb      # Diagnóstico de coyuntura (3 figuras y tabla)
│   ├── 02_relaciones.ipynb              # Correlaciones de la TPM con rezagos de 0 a 12 meses
│   ├── 03_sarima.ipynb                  # Modelo ARIMA: ADF, selección por AIC/BIC y walk-forward
│   ├── Regla_Taylor.ipynb               # Regla de Taylor: especificación y estimación
│   ├── robustez_expectativas_11m.ipynb  # Comparación de versiones de la regla de Taylor
│   └── 05_evaluacion_proyeccion.ipynb   # Tabla de métricas, proyección a 24 meses y escenarios
├── src/
│   ├── config.py             # Catálogo de series y rutas
│   ├── extraccion.py         # Descarga desde APIs BCCh y FRED
│   ├── carga_db.py           # Crea el esquema y carga la base
│   ├── preparacion.py        # Base mensual común que usan todos los notebooks
│   ├── evaluacion.py         # Métricas (RMSE, MAE, R2 fuera de muestra), benchmark y walk-forward
│   ├── modelos.py            # Regla de Taylor, ARIMA y supuestos de proyección (IPoM)
│   ├── dashboard.py          # Genera el dashboard en dashboard/
│   ├── buscar_series.py      # Busca códigos de series en el catálogo del BCCh
│   └── exportar_powerbi.py   # Crea la vista vista_monitor en la base (variaciones en SQL)
├── sql/
│   ├── Esquema.sql           # 3 tablas: temas, series, observaciones
│   └── Consultas.sql         # JOIN, GROUP BY, funciones de ventana y control de calidad
├── dashboard/
│   └── dashboard_coyuntura.png
├── .env.example              # Plantilla de credenciales
├── requirements.txt
└── README.md
```

## Requisitos
* Python 3.11 o superior
* Credenciales gratuitas de las APIs:
  * BCCh: registro en https://si3.bcentral.cl/Siete/es/Siete/API
  * FRED: API key en https://fred.stlouisfed.org/docs/api/api_key.html

## Reproducción paso a paso

1. Clonar el repositorio e instalar dependencias
```bash
git clone https://github.com/SebaRozas/DreamTeamUDP.git
cd DreamTeamUDP
python -m venv .venv
source .venv/bin/activate        # en Windows: .venv\Scripts\activate
pip install -r requirements.txt
```

2. Configurar credenciales

Copiar la plantilla y completar con las credenciales propias:
```bash
cp .env.example .env             # en Windows: copy .env.example .env
```
Luego editar `.env` con `BCCH_USUARIO`, `BCCH_PASSWORD` y `FRED_API_KEY`. El archivo `.env` está en `.gitignore` y **nunca** debe subirse a GitHub.

3. Extraer las series y cargar la base de datos

La extracción usa una fecha de corte fija para que todos obtengan exactamente la misma base:
```bash
python src/carga_db.py --hasta 2026-10-31
```
Esto descarga las series, crea `data/coyuntura.db` con el esquema de `sql/Esquema.sql` y carga las observaciones. Revisar que las 14 series aparezcan con `[OK]`.

4. Verificar las consultas SQL (opcional, requiere `sqlite3`)
```bash
sqlite3 data/coyuntura.db
.read sql/Consultas.sql
.quit
```

5. Ejecutar los notebooks en orden

Todos los notebooks cargan los datos con `cargar_panel_mensual()` de `src/preparacion.py`, que entrega la muestra común mensual entre 2011-01 y 2026-09 (el Imacec de octubre aún no estaba publicado a la fecha de corte).

| Orden | Notebook | Qué hace |
|---|---|---|
| 1 | `01_analisis_coyuntura.ipynb` | Diagnóstico de coyuntura |
| 2 | `02_relaciones.ipynb` | Relaciones y rezagos con la TPM |
| 3 | `03_sarima.ipynb` | Modelo ARIMA |
| 4 | `Regla_Taylor.ipynb` | Regla de Taylor |
| 5 | `robustez_expectativas_11m.ipynb` | Robustez de la especificación de la regla |
| 6 | `05_evaluacion_proyeccion.ipynb` | Tabla de métricas, proyección a 24 meses y escenarios de riesgo |

Todos los modelos usan la misma partición: entrenamiento 2011-01 a 2023-06 y evaluación fuera de muestra desde 2023-07.

6. Generar el dashboard
```bash
python src/dashboard.py
```
Guarda la imagen en `dashboard/dashboard_coyuntura.png`. El dashboard calcula el pronóstico con las mismas funciones de `src/modelos.py` que usa `05_evaluacion_proyeccion.ipynb`, así que no requiere correr los notebooks antes.

### Probar sin credenciales
Para verificar que el pipeline funciona antes de tener las claves de las APIs:
```bash
python src/carga_db.py --demo --hasta 2026-10-31
```
Los datos del modo demo son sintéticos y no tienen significado económico: sirven solo para probar el pipeline, nunca para analizar.