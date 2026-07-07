"""
중앙 그래프 싱글톤 리로드 유틸리티

그래프 JSON이 디스크에서 변경된 후,
reload_all_graph_singletons()을 호출하면
프로세스 내 모든 캐시된 GraphIndex/Recommender를 갱신합니다.
"""

import logging

logger = logging.getLogger(__name__)


def reload_all_graph_singletons() -> list[str]:
    """
    모든 그래프 싱글톤을 in-place reload.

    대상:
    1. comparison._graph_index (GraphIndex)
    2. recommendation._recommender (JSONRecommender → Recommender → GraphIndex)
    """
    reloaded = []

    # 1. comparison.py의 GraphIndex 싱글톤
    try:
        from graphs.agents import comparison
        if comparison._graph_index is not None:
            comparison._graph_index.reload()
            reloaded.append("comparison._graph_index")
    except Exception as e:
        logger.error(f"comparison._graph_index 리로드 실패: {e}")

    # 2. recommendation.py의 JSONRecommender 싱글톤
    try:
        from graphs.agents import recommendation
        if recommendation._recommender is not None:
            recommendation._recommender.reload()
            reloaded.append("recommendation._recommender")
    except Exception as e:
        logger.error(f"recommendation._recommender 리로드 실패: {e}")

    logger.info(f"그래프 싱글톤 리로드 완료: {reloaded}")
    return reloaded
