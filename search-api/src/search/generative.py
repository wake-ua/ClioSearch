# Script empleado para la extracción de keywords de una intención y generación
# de contenido auxiliar mediante modelos generativos.

import os

# Servicios externos
from langchain_openai import ChatOpenAI
from langchain_core.output_parsers import JsonOutputParser
from langchain_core.prompts import PromptTemplate

# Importación del config del servicio (estructura actual: src/search)
from search.config import (
    GENERATIVE_MODEL_NAME,
)


class GenerativeEngine:
    def __init__(self, model_name, logger):
        print("Created Generative Engine")

        # API key tomada desde variables de entorno
        self.api_key = os.getenv("OPENAI_API_KEY", "")
        self.model_name = model_name
        self.logger = logger

        # Inicialización del modelo LLM
        self.llm = ChatOpenAI(
            model=model_name,
            temperature=0,
        )

    # ------------------------------------------------------------------
    # Dada una intención, extrae keywords mediante un LLM
    def get_keywords(self, intent, adicional=False):
        if adicional:
            intent_template = """
            Actúa como un experto en analítica de datos.
            Dime hasta 6 consultas que harías a portales de datos que ayuden a resolver la tarea.
            Cada consulta tiene entre 3 y 5 palabras y debe ser única.

            Para cada consulta aporta:
            - Una descripción (10 a 30 palabras).
            - Un título (3 a 5 palabras).

            Genera una introducción (máx. 60 palabras) explicando por qué son útiles.
            No uses listas.

            Sé realista: deben ser datos habitualmente disponibles en abierto.

            Adicionalmente, indica portales o APIs donde encontrar datasets.
            Céntrate en España salvo que se indique lo contrario.
            Usa HTML para maquetar el resultado.

            La respuesta debe devolverse en formato JSON con la estructura {response_format}.
            La tarea es la siguiente: {task}.
            """
            response_format = """{
                "intro":"...",
                "extra":"...",
                "keywords":[
                    {"desc":"...", "titulo":"...", "consulta":"..."},
                    {"desc":"...", "titulo":"...", "consulta":"..."},
                    {"desc":"...", "titulo":"...", "consulta":"..."}
                ]
            }"""
        else:
            intent_template = """
            Actúa como un experto en analítica de datos.
            Dime hasta 6 consultas que harías a portales de datos que ayuden a resolver la tarea.
            Cada consulta tiene entre 3 y 5 palabras y debe ser única.

            Para cada consulta aporta:
            - Una descripción (10 a 30 palabras).
            - Un título (3 a 5 palabras).

            Genera una introducción (máx. 60 palabras) explicando por qué son útiles.
            No uses listas.

            Sé realista: deben ser datos habitualmente disponibles en abierto.

            La respuesta debe devolverse en formato JSON con la estructura {response_format}.
            La tarea es la siguiente: {task}.
            """
            response_format = """{
                "intro":"...",
                "keywords":[
                    {"desc":"...", "titulo":"...", "consulta":"..."},
                    {"desc":"...", "titulo":"...", "consulta":"..."},
                    {"desc":"...", "titulo":"...", "consulta":"..."}
                ]
            }"""

        parser = JsonOutputParser()

        prompt_template = PromptTemplate(
            input_variables=["task"],
            template=intent_template,
            partial_variables={
                "format_instructions": parser.get_format_instructions()
            },
        )

        chain = prompt_template | self.llm | parser

        try:
            return chain.invoke(
                {"task": intent, "format": response_format}
            )
        except Exception as e:
            self.logger.exception(f"[get_keywords] Error: {e}")
            print(f"[get_keywords] Error: {e}")
            return []

    # ------------------------------------------------------------------
    # Dado un dataset, genera sugerencias de análisis
    def get_suggestions(self, dataset_uid, db):
        try:
            meta = db.get_item(dataset_uid)
            if not meta["hits"]:
                return {"response": "No encontrado"}

            meta_src = meta["hits"][0]["_source"]
            title = meta_src.get("title", "")
            description = meta_src.get("description", "")

            recursos = db.get_all_resources_by_dataset_uid("contenidos", dataset_uid)
            cabeceras = db.get_all_resources_by_dataset_uid("cabeceras", dataset_uid)

            headers_map = {}
            for cab in cabeceras:
                fname = cab.get("resource_fileName") or cab.get("resource_path")
                cab_text = cab.get("text", "")
                if cab_text:
                    headers_map[fname] = cab_text.split("\n")[0]

            if not recursos:
                return {"response": "No hay recursos CSV asociados a este dataset"}

            analyses = []

            for recurso in recursos:
                csv_text = recurso.get("text", "")
                resource_name = recurso.get("resource_fileName") or recurso.get("resource_name")
                header_line = headers_map.get(resource_name, "")

                if not csv_text:
                    continue

                sample_rows = csv_text.split("\n")[0:10]
                sample_str = "\n".join(sample_rows)

                parser = JsonOutputParser()
                response_format = """[
                    {"titulo":"...", "desc":"..."},
                    {"titulo":"...", "desc":"..."},
                    {"titulo":"...", "desc":"..."},
                    {"titulo":"...", "desc":"..."}
                ]"""

                template = f"""
                Di 4 análisis que se puedan hacer a un dataset con título "{title}"
                y descripción "{description}".

                Recurso: "{resource_name}"
                Cabecera: "{header_line}"
                Muestra de filas (sin cabecera):
                {{sample}}

                Devuelve únicamente el JSON con la estructura:
                {response_format}
                """

                prompt = PromptTemplate(
                    template=template,
                    input_variables=["sample"],
                    partial_variables={
                        "format_instructions": parser.get_format_instructions()
                    },
                )

                chain = prompt | self.llm | parser
                res = chain.invoke({"sample": sample_str})

                analyses.append(
                    {
                        "resource_name": resource_name,
                        "analysis": res,
                    }
                )

            return {
                "dataset_uid": dataset_uid,
                "title": title,
                "description": description,
                "analyses": analyses,
            }

        except Exception as e:
            print(f"[full_dataset_analysis] Error: {e}")
            self.logger.exception(f"[full_dataset_analysis] Error: {e}")
            return {"response": "Error generando el análisis"}

    # ------------------------------------------------------------------
    # Generación de fuentes de datos externas
    def get_data_sources_response(self, query):
        prompt_instructions = """
        Dime portales, APIs o fuentes abiertas donde se puedan encontrar datasets
        para la consulta indicada.
        Céntrate en España salvo que se indique otro territorio.

        Para cada fuente, proporciona un enlace válido y clickable (HTML).
        Consulta: {query}
        """

        prompt_template = PromptTemplate(
            input_variables=["query"],
            template=prompt_instructions,
        )

        chain = prompt_template | self.llm
        res = chain.invoke({"query": query})
        return res.content

    # ------------------------------------------------------------------
    # Genera un título representativo para un grupo de datasets
    def generate_group_title(self, titles):
        prompt_template_str = """
        Dado el siguiente conjunto de títulos de datasets, genera un título breve
        y representativo que resuma su temática común.

        Títulos:
        {titulos}

        Título:
        """

        prompt = PromptTemplate(
            input_variables=["titulos"],
            template=prompt_template_str,
        )

        try:
            joined_titles = "\n".join(f"- {t}" for t in titles)
            chain = prompt | self.llm
            res = chain.invoke({"titulos": joined_titles})
            return res.content.strip()
        except Exception as e:
            print(f"[LLM TITLE] Error generando título representativo: {e}")
            self.logger.exception(f"[LLM TITLE] Error generando título representativo: {e}")
            return titles[0] if titles else "Grupo sin título"
