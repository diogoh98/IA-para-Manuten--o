"""
embeddings.py
=============
Módulo de geração e persistência de vetores semânticos para o
Assistente de Manutenção Industrial.

Responsabilidades:
    - Carregar os registros processados pelo preprocessamento.py
    - Gerar vetores (embeddings) para cada campo 'texto_embedding'
    - Persistir os vetores e metadados em disco (.npy + .json)
    - Expor a função principal usada pelo banco_vetorial.py

Backends suportados (em ordem de preferência):
    1. SentenceTransformer  — modelo multilingual MiniLM (recomendado para TCC)
       pip install sentence-transformers
       → Vetor de 384 dimensões; captura semântica real em português

    2. TF-IDF (sklearn)     — fallback sem GPU/download; já disponível
       → Vetor esparso; funciona bem para prototipagem e testes

Uso (linha de comando):
    python embeddings.py --entrada dados/relatorios_processados.json
                         --saida   dados/embeddings/
                         --backend sbert          # ou tfidf

Uso (como módulo):
    from embeddings import GeradorEmbeddings
    gerador = GeradorEmbeddings(backend="sbert")
    gerador.indexar("dados/relatorios_processados.json")
    vetor = gerador.vetorizar("motor nao parte vibração excessiva")

Requisitos mínimos (fallback TF-IDF):
    numpy, scikit-learn, json, pathlib

Requisitos recomendados (SBERT):
    pip install sentence-transformers torch
"""

# ─────────────────────────────────────────────────────────────────────────────
# Importações
# ─────────────────────────────────────────────────────────────────────────────
import json
import logging
import argparse
import time
from pathlib import Path
from abc import ABC, abstractmethod

import numpy as np
from sklearn.metrics.pairwise import cosine_similarity
from sklearn.feature_extraction.text import TfidfVectorizer
import pickle

# ─────────────────────────────────────────────────────────────────────────────
# Logging
# ─────────────────────────────────────────────────────────────────────────────
logging.basicConfig(
    level=logging.INFO,
    format="%(asctime)s [%(levelname)s] %(message)s",
    datefmt="%Y-%m-%d %H:%M:%S",
)
log = logging.getLogger(__name__)

# ─────────────────────────────────────────────────────────────────────────────
# Constantes
# ─────────────────────────────────────────────────────────────────────────────
MODELO_SBERT_DEFAULT = "sentence-transformers/paraphrase-multilingual-MiniLM-L12-v2"
# Escolha técnica: modelo multilingual treinado em 50+ línguas incluindo pt-BR.
# Dimensão 384 — bom equilíbrio entre qualidade semântica e velocidade.
# Alternativa maior (melhor qualidade, mais lento):
#   "sentence-transformers/paraphrase-multilingual-mpnet-base-v2"  → 768 dims

ARQUIVO_VETORES   = "embeddings.npy"
ARQUIVO_METADADOS = "metadados.json"
ARQUIVO_MODELO    = "modelo_tfidf.pkl"  # só usado no backend TF-IDF


# ─────────────────────────────────────────────────────────────────────────────
# Interface abstrata — permite trocar o backend sem alterar o restante do sistema
# ─────────────────────────────────────────────────────────────────────────────

class BackendEmbedding(ABC):
    """Contrato que todo backend de embedding deve implementar."""

    @abstractmethod
    def fit(self, textos: list[str]) -> None:
        """Treina ou carrega o modelo com os textos do corpus."""

    @abstractmethod
    def transformar(self, textos: list[str]) -> np.ndarray:
        """Converte uma lista de textos em matriz de vetores (N × D)."""

    @property
    @abstractmethod
    def nome(self) -> str:
        """Identificador legível do backend."""

    @property
    @abstractmethod
    def dimensoes(self) -> int:
        """Número de dimensões do vetor gerado."""


# ─────────────────────────────────────────────────────────────────────────────
# Backend 1 — Sentence-BERT (recomendado)
# ─────────────────────────────────────────────────────────────────────────────

class BackendSBERT(BackendEmbedding):
    """
    Gera embeddings usando o modelo Sentence-BERT multilingual.

    O modelo é baixado automaticamente do HuggingFace Hub na primeira execução
    (~90 MB) e cacheado localmente em ~/.cache/huggingface.

    Args:
        nome_modelo: Identificador do modelo HuggingFace.
                     Padrão: paraphrase-multilingual-MiniLM-L12-v2
    """

    def __init__(self, nome_modelo: str = MODELO_SBERT_DEFAULT) -> None:
        self._nome_modelo = nome_modelo
        self._modelo = None
        self._dim: int = 0

    def fit(self, textos: list[str]) -> None:
        """
        Carrega o modelo SBERT. O método fit() existe apenas para manter
        a interface uniforme com o TF-IDF — o SBERT não precisa de treino.
        """
        try:
            from sentence_transformers import SentenceTransformer
        except ImportError:
            raise ImportError(
                "sentence-transformers não está instalado.\n"
                "Execute: pip install sentence-transformers\n"
                "Ou use --backend tfidf para o modo de fallback."
            )
        log.info(f"Carregando modelo SBERT: {self._nome_modelo}")
        self._modelo = SentenceTransformer(self._nome_modelo)
        # Descobre dimensão com um texto de teste
        self._dim = self._modelo.encode(["teste"], show_progress_bar=False).shape[1]
        log.info(f"  Modelo carregado. Dimensão do vetor: {self._dim}")

    def transformar(self, textos: list[str]) -> np.ndarray:
        """
        Codifica os textos em vetores.

        Args:
            textos: Lista de strings (campo 'texto_embedding' processado).

        Returns:
            Matriz NumPy float32 de shape (N, 384).
        """
        if self._modelo is None:
            raise RuntimeError("Chame fit() antes de transformar().")
        log.info(f"Gerando vetores SBERT para {len(textos)} textos...")
        t0 = time.time()
        vetores = self._modelo.encode(
            textos,
            show_progress_bar=True,
            batch_size=32,
            convert_to_numpy=True,
            normalize_embeddings=True,  # L2-norm → similaridade coseno = produto escalar
        )
        log.info(f"  Concluído em {time.time() - t0:.1f}s — shape: {vetores.shape}")
        return vetores.astype(np.float32)

    @property
    def nome(self) -> str:
        return f"sbert:{self._nome_modelo}"

    @property
    def dimensoes(self) -> int:
        return self._dim


# ─────────────────────────────────────────────────────────────────────────────
# Backend 2 — TF-IDF (fallback; sem download; bom para testes)
# ─────────────────────────────────────────────────────────────────────────────

class BackendTFIDF(BackendEmbedding):
    """
    Gera vetores TF-IDF usando scikit-learn.

    Não captura semântica profunda, mas funciona sem GPU ou download de modelos.
    Útil para:
        - Desenvolvimento e testes locais rápidos
        - Validação do pipeline ponta-a-ponta antes de instalar SBERT
        - Comparação de baseline no TCC (Seção 4 de Resultados)

    Args:
        max_features: Tamanho máximo do vocabulário TF-IDF.
    """

    def __init__(self, max_features: int = 5000) -> None:
        self._vectorizer = TfidfVectorizer(
            max_features=max_features,
            ngram_range=(1, 2),     # unigramas + bigramas (ex: "rolamento desgastado")
            sublinear_tf=True,      # TF logarítmico — reduz peso de termos muito frequentes
            min_df=1,               # aceita termos que aparecem pelo menos 1x
        )
        self._dim: int = 0
        self._fitted: bool = False

    def fit(self, textos: list[str]) -> None:
        """Treina o vocabulário TF-IDF com o corpus completo."""
        log.info(f"Treinando TF-IDF em {len(textos)} textos...")
        self._vectorizer.fit(textos)
        self._dim = len(self._vectorizer.vocabulary_)
        self._fitted = True
        log.info(f"  Vocabulário: {self._dim} termos.")

    def transformar(self, textos: list[str]) -> np.ndarray:
        """
        Converte textos em matriz TF-IDF densa.

        Args:
            textos: Lista de strings.

        Returns:
            Matriz NumPy float32 de shape (N, vocab_size).
        """
        if not self._fitted:
            raise RuntimeError("Chame fit() antes de transformar().")
        matriz_esparsa = self._vectorizer.transform(textos)
        # Converte para denso — para N pequeno (<10k registros) é viável
        return matriz_esparsa.toarray().astype(np.float32)

    def salvar_modelo(self, caminho: Path) -> None:
        """Persiste o vectorizer treinado em disco com pickle."""
        with open(caminho, "wb") as f:
            pickle.dump(self._vectorizer, f)
        log.info(f"  Modelo TF-IDF salvo em: {caminho}")

    def carregar_modelo(self, caminho: Path) -> None:
        """Carrega um vectorizer previamente treinado."""
        with open(caminho, "rb") as f:
            self._vectorizer = pickle.load(f)
        self._dim = len(self._vectorizer.vocabulary_)
        self._fitted = True
        log.info(f"  Modelo TF-IDF carregado de: {caminho}")

    @property
    def nome(self) -> str:
        return "tfidf"

    @property
    def dimensoes(self) -> int:
        return self._dim


# ─────────────────────────────────────────────────────────────────────────────
# Classe principal — orquestra todo o processo de indexação
# ─────────────────────────────────────────────────────────────────────────────

class GeradorEmbeddings:
    """
    Orquestra a geração e persistência de vetores para o banco de casos.

    Fluxo principal:
        1. Carregar JSON gerado pelo preprocessamento.py
        2. Inicializar o backend escolhido (SBERT ou TF-IDF)
        3. Gerar vetores para todos os registros
        4. Salvar vetores (.npy) + metadados (.json) para o banco vetorial

    Args:
        backend: "sbert" (recomendado) ou "tfidf" (fallback).
        dir_saida: Diretório onde os arquivos gerados serão salvos.

    Example:
        >>> gerador = GeradorEmbeddings(backend="tfidf")
        >>> gerador.indexar("dados/relatorios_processados.json")
        >>> resultados = gerador.buscar("motor nao parte vibração", top_k=3)
    """

    def __init__(
        self,
        backend: str = "sbert",
        dir_saida: str | Path = "dados/embeddings",
    ) -> None:
        self.dir_saida = Path(dir_saida)
        self.dir_saida.mkdir(parents=True, exist_ok=True)

        self._backend = self._criar_backend(backend)
        self._vetores: np.ndarray | None = None
        self._registros: list[dict] = []
        self._indexado: bool = False

    # ── Criação do backend ────────────────────────────────────────────────

    @staticmethod
    def _criar_backend(nome: str) -> BackendEmbedding:
        """Instancia o backend correto a partir do nome em string."""
        backends = {
            "sbert":  BackendSBERT,
            "tfidf":  BackendTFIDF,
        }
        if nome not in backends:
            raise ValueError(
                f"Backend '{nome}' desconhecido. Use: {list(backends.keys())}"
            )
        return backends[nome]()

    # ── Indexação do corpus ───────────────────────────────────────────────

    def indexar(self, caminho_json: str | Path) -> None:
        """
        Carrega os registros, gera os vetores e persiste em disco.

        Args:
            caminho_json: Caminho para o JSON gerado pelo preprocessamento.py.
        """
        caminho_json = Path(caminho_json)
        if not caminho_json.exists():
            raise FileNotFoundError(f"Arquivo não encontrado: {caminho_json}")

        log.info(f"Carregando registros de: {caminho_json}")
        with open(caminho_json, encoding="utf-8") as f:
            self._registros = json.load(f)
        log.info(f"  {len(self._registros)} registros carregados.")

        textos = [r["texto_embedding"] for r in self._registros]

        # Treina (TF-IDF) ou carrega (SBERT) o modelo
        self._backend.fit(textos)

        # Gera os vetores para todo o corpus
        self._vetores = self._backend.transformar(textos)

        # Persiste
        self._salvar()
        self._indexado = True
        log.info("Indexação concluída.")

    # ── Vetorização de consulta nova ──────────────────────────────────────

    def vetorizar(self, texto: str) -> np.ndarray:
        """
        Converte um texto de consulta no mesmo espaço vetorial do corpus.

        Args:
            texto: Texto bruto do técnico (sintoma ou descrição).

        Returns:
            Vetor NumPy shape (1, D).
        """
        if not self._indexado:
            raise RuntimeError("Chame indexar() antes de vetorizar().")
        return self._backend.transformar([texto])

    # ── Busca por similaridade ────────────────────────────────────────────

    def buscar(self, consulta: str, top_k: int = 5) -> list[dict]:
        """
        Retorna os top_k casos mais similares à consulta.

        A similaridade é calculada por cosseno entre o vetor da consulta
        e todos os vetores do corpus indexado.

        Args:
            consulta: Texto descrevendo o problema atual.
            top_k:    Número de casos a retornar.

        Returns:
            Lista de dicionários ordenada por similaridade decrescente.
            Cada dict contém os campos do registro + chave 'similaridade' (0–1).

        Example:
            >>> resultados = gerador.buscar("motor vibrando muito", top_k=3)
            >>> for r in resultados:
            ...     print(r['similaridade'], r['texto_resposta'])
        """
        if not self._indexado:
            raise RuntimeError("Chame indexar() antes de buscar().")

        vetor_consulta = self.vetorizar(consulta)

        # Similaridade coseno entre consulta e todos os vetores do corpus
        # Shape: (1, N) → achata para (N,)
        scores = cosine_similarity(vetor_consulta, self._vetores)[0]

        # Índices dos top_k maiores scores
        indices_top = np.argsort(scores)[::-1][:top_k]

        resultados = []
        for idx in indices_top:
            registro = dict(self._registros[idx])
            registro["similaridade"] = float(round(scores[idx], 4))
            # Converte para porcentagem de confiança (0–100%)
            registro["confianca_pct"] = float(round(scores[idx] * 100, 1))
            resultados.append(registro)

        return resultados

    # ── Persistência ──────────────────────────────────────────────────────

    def _salvar(self) -> None:
        """Salva vetores (.npy) e metadados (.json) no diretório de saída."""
        # Vetores — formato binário NumPy (rápido e eficiente)
        caminho_vetores = self.dir_saida / ARQUIVO_VETORES
        np.save(caminho_vetores, self._vetores)
        log.info(f"Vetores salvos em: {caminho_vetores}  shape={self._vetores.shape}")

        # Metadados — registros completos como JSON (base do banco vetorial)
        caminho_meta = self.dir_saida / ARQUIVO_METADADOS
        with open(caminho_meta, "w", encoding="utf-8") as f:
            json.dump(self._registros, f, ensure_ascii=False, indent=2)
        log.info(f"Metadados salvos em: {caminho_meta}")

        # Modelo TF-IDF (se aplicável) — necessário para vetorizar consultas futuras
        if isinstance(self._backend, BackendTFIDF):
            self._backend.salvar_modelo(self.dir_saida / ARQUIVO_MODELO)

        # Manifesto — registra configuração do índice para rastreabilidade
        manifesto = {
            "backend":    self._backend.nome,
            "dimensoes":  self._backend.dimensoes,
            "n_registros": len(self._registros),
            "arquivos": {
                "vetores":   ARQUIVO_VETORES,
                "metadados": ARQUIVO_METADADOS,
            },
        }
        with open(self.dir_saida / "manifesto.json", "w") as f:
            json.dump(manifesto, f, indent=2)

    def carregar_indice(self) -> None:
        """
        Carrega índice já gerado anteriormente (evita regenerar na inicialização).

        Útil para a interface Streamlit: carrega vetores do disco em vez de
        recalcular a cada reinicialização da aplicação.
        """
        caminho_vetores = self.dir_saida / ARQUIVO_VETORES
        caminho_meta    = self.dir_saida / ARQUIVO_METADADOS
        caminho_modelo  = self.dir_saida / ARQUIVO_MODELO

        if not caminho_vetores.exists():
            raise FileNotFoundError(
                f"Índice não encontrado em {self.dir_saida}. "
                "Execute indexar() primeiro."
            )

        self._vetores = np.load(caminho_vetores)
        with open(caminho_meta, encoding="utf-8") as f:
            self._registros = json.load(f)

        # Carrega modelo TF-IDF se for o backend em uso
        if isinstance(self._backend, BackendTFIDF) and caminho_modelo.exists():
            self._backend.carregar_modelo(caminho_modelo)

        self._indexado = True
        log.info(
            f"Índice carregado: {len(self._registros)} registros, "
            f"vetores shape={self._vetores.shape}"
        )


# ─────────────────────────────────────────────────────────────────────────────
# Entrada CLI
# ─────────────────────────────────────────────────────────────────────────────

def _parse_args() -> argparse.Namespace:
    parser = argparse.ArgumentParser(
        description="Geração de vetores semânticos para o banco de casos de manutenção."
    )
    parser.add_argument(
        "--entrada", "-e", required=True,
        help="JSON gerado pelo preprocessamento.py",
    )
    parser.add_argument(
        "--saida", "-s", default="dados/embeddings",
        help="Diretório de saída dos vetores (padrão: dados/embeddings)",
    )
    parser.add_argument(
        "--backend", "-b", default="tfidf", choices=["sbert", "tfidf"],
        help="Backend de embedding: sbert (recomendado) ou tfidf (fallback)",
    )
    parser.add_argument(
        "--consulta", "-q", default=None,
        help="(Opcional) Testa uma consulta após indexar e imprime os top-5 resultados",
    )
    return parser.parse_args()


if __name__ == "__main__":
    args = _parse_args()

    gerador = GeradorEmbeddings(backend=args.backend, dir_saida=args.saida)
    gerador.indexar(args.entrada)

    if args.consulta:
        print(f"\n{'═'*70}")
        print(f"CONSULTA DE TESTE: \"{args.consulta}\"")
        print(f"{'═'*70}")
        resultados = gerador.buscar(args.consulta, top_k=5)
        for i, r in enumerate(resultados, 1):
            print(f"\n{'─'*70}")
            print(f"#{i}  Confiança: {r['confianca_pct']}%  |  "
                  f"Score: {r['similaridade']}  |  ID: {r['id']}")
            print(f"Equipamento : {r['equipamento']} ({r['tipo_falha']})")
            print(f"Severidade  : {r['severidade']}")
            print()
            print(r["texto_resposta"])
