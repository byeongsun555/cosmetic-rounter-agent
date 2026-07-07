"""
Streamlit 멀티 에이전트 채팅 UI
"""

import streamlit as st
import uuid
import tempfile
from pathlib import Path

from api.services.graph_agent_service import GraphAgentService


st.set_page_config(
    page_title="AI 피부 분석 & 화장품 추천",
    page_icon="🧴",
    layout="wide",
)

st.title("🧴 AI 피부 분석 & 화장품 추천")
st.caption("LangGraph 멀티 에이전트 시스템 | 피부분석 + 상담 + 추천 + 제품비교")


# ── 세션 초기화 ──
if "session_id" not in st.session_state:
    st.session_state.session_id = str(uuid.uuid4())
if "chat_messages" not in st.session_state:
    st.session_state.chat_messages = []
if "uploaded_image_path" not in st.session_state:
    st.session_state.uploaded_image_path = None


# ── 사이드바: 설정 & 이미지 업로드 ──
with st.sidebar:
    st.header("설정")

    # 이미지 업로드
    uploaded = st.file_uploader(
        "피부 이미지 업로드",
        type=["jpg", "jpeg", "png"],
        help="피부 분석을 위한 이미지를 업로드하세요",
    )

    if uploaded:
        # 임시 파일로 저장
        suffix = Path(uploaded.name).suffix
        with tempfile.NamedTemporaryFile(delete=False, suffix=suffix, dir="/tmp") as f:
            f.write(uploaded.getvalue())
            st.session_state.uploaded_image_path = f.name

        st.image(uploaded, caption="업로드된 이미지", use_container_width=True)

    st.divider()

    # 피부 정보 (선택)
    skin_type = st.selectbox(
        "피부 타입 (선택)",
        ["자동 감지", "지성", "건성", "민감성", "복합성", "정상"],
    )

    sensitivity = st.selectbox(
        "민감도 (선택)",
        ["자동 감지", "낮음", "보통", "높음"],
    )

    st.divider()

    if st.button("대화 초기화", use_container_width=True):
        service = GraphAgentService.get_instance()
        service.clear_session(st.session_state.session_id)
        st.session_state.chat_messages = []
        st.session_state.session_id = str(uuid.uuid4())
        st.session_state.uploaded_image_path = None
        st.rerun()

    st.divider()
    st.markdown("""
    **사용법:**
    - 💬 텍스트로 피부 고민 상담
    - 📸 이미지 업로드 후 "분석해줘"
    - 🔍 "A제품과 B제품 비교해줘"
    - 💊 "여드름에 좋은 제품 추천해줘"
    """)


# ── 채팅 히스토리 표시 ──
for msg in st.session_state.chat_messages:
    with st.chat_message(msg["role"]):
        st.markdown(msg["content"])

        # 추천 제품 카드
        if msg.get("recommendations"):
            _render_recommendations(msg["recommendations"])


def _render_recommendations(recs: list):
    """추천 제품 카드 렌더링"""
    st.markdown("---")
    st.subheader("🛍 추천 제품")

    for rec in recs[:5]:
        brand = f" ({rec.get('brand', '')})" if rec.get("brand") else ""
        with st.expander(f"**{rec['rank']}위. {rec['product']}{brand}** (점수: {rec.get('score', 0)})"):
            st.write(f"**카테고리:** {rec.get('category', '')}")
            st.write(f"**추천 이유:** {rec.get('reason', '')}")

            key_ings = rec.get("key_ingredients", [])
            if key_ings:
                st.write(f"**핵심 성분:** {', '.join(key_ings[:5])}")

            effects = rec.get("matched_effects", [])
            if effects:
                st.write(f"**기대 효과:** {', '.join(effects[:5])}")

            cautions = rec.get("cautions", [])
            if cautions:
                st.warning(f"주의: {', '.join(cautions[:3])}")


# ── 채팅 입력 ──
if prompt := st.chat_input("피부 고민이나 질문을 입력하세요..."):
    # 사용자 메시지 추가
    st.session_state.chat_messages.append({"role": "user", "content": prompt})
    with st.chat_message("user"):
        st.markdown(prompt)

    # 에이전트 호출
    with st.chat_message("assistant"):
        with st.spinner("분석 중..."):
            service = GraphAgentService.get_instance()

            # 옵션 처리
            skin = None if skin_type == "자동 감지" else skin_type
            sens = None if sensitivity == "자동 감지" else sensitivity

            result = service.process_message(
                message=prompt,
                session_id=st.session_state.session_id,
                image_path=st.session_state.uploaded_image_path,
                skin_type=skin,
                sensitivity=sens,
            )

            response_text = result.get("response", "응답을 생성하지 못했습니다.")
            st.markdown(response_text)

            # 추천 제품이 있으면 카드 렌더링
            recs = result.get("recommendations")
            if recs:
                _render_recommendations(recs)

            # 메시지 저장
            msg_data = {"role": "assistant", "content": response_text}
            if recs:
                msg_data["recommendations"] = recs
            st.session_state.chat_messages.append(msg_data)

            # 이미지는 한 번만 사용
            st.session_state.uploaded_image_path = None

            # 상담 진행 상태 표시
            if result.get("consultation_active"):
                st.info("💬 상담이 진행 중입니다. 질문에 답변해주세요.")
