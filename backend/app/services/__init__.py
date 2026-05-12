# Services module — lazy imports to avoid loading heavy ML deps at package init time.
# Each service is imported on-demand via get_xxx_service() functions in their respective modules.


def __getattr__(name):
    _lazy_map = {
        "GemmaService": "app.services.gemma_service",
        "get_gemma_service": "app.services.gemma_service",
        "load_gemma_model": "app.services.gemma_service",
        "unload_gemma_model": "app.services.gemma_service",
        "Hunyuan3DService": "app.services.hunyuan3d_service",
        "get_hunyuan3d_service": "app.services.hunyuan3d_service",
        "load_hunyuan3d_model": "app.services.hunyuan3d_service",
        "reconstruct_3d": "app.services.hunyuan3d_service",
        "unload_hunyuan3d_model": "app.services.hunyuan3d_service",
        "RAGService": "app.services.rag_service",
        "get_rag_service": "app.services.rag_service",
        "init_rag_service": "app.services.rag_service",
        "search_documents": "app.services.rag_service",
        "KnowledgeGraphService": "app.services.kg_service",
        "get_kg_service": "app.services.kg_service",
        "init_kg_service": "app.services.kg_service",
        "disconnect_kg_service": "app.services.kg_service",
    }
    if name in _lazy_map:
        import importlib
        mod = importlib.import_module(_lazy_map[name])
        attr = getattr(mod, name)
        return attr
    raise AttributeError(f"module 'app.services' has no attribute '{name}'")


__all__ = [
    "GemmaService", "get_gemma_service", "load_gemma_model", "unload_gemma_model",
    "Hunyuan3DService", "get_hunyuan3d_service", "load_hunyuan3d_model",
    "reconstruct_3d", "unload_hunyuan3d_model",
    "RAGService", "get_rag_service", "init_rag_service", "search_documents",
    "KnowledgeGraphService", "get_kg_service", "init_kg_service", "disconnect_kg_service",
]
