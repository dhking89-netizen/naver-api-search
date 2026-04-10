import streamlit as st
import pandas as pd
import plotly.express as px
import plotly.graph_objects as go
import requests
import json
import os
from datetime import datetime, timedelta
from dotenv import load_dotenv

# .env 로드 (로컬 환경용)
load_dotenv()

# 페이지 설정
st.set_page_config(
    page_title="네이버 실시간 시장 동향 대시보드",
    page_icon="📊",
    layout="wide",
    initial_sidebar_state="expanded"
)

# 커스텀 CSS (Premium Look)
st.markdown("""
    <style>
    .main {
        background-color: #f5f7f9;
    }
    .stMetric {
        background-color: white;
        padding: 20px;
        border-radius: 10px;
        box-shadow: 0 4px 6px rgba(0,0,0,0.1);
    }
    .stTabs [data-baseweb="tab-list"] {
        gap: 20px;
    }
    .stTabs [data-baseweb="tab"] {
        height: 50px;
        white-space: pre-wrap;
        background-color: #ffffff;
        border-radius: 5px 5px 0 0;
        gap: 1px;
        padding-top: 10px;
        padding-bottom: 10px;
    }
    </style>
    """, unsafe_allow_html=True)

# API 인증 정보 (Streamlit Secrets 우선, 없으면 환경변수 사용)
CLIENT_ID = st.secrets.get("NAVER_CLIENT_ID") or os.getenv("NAVER_CLIENT_ID")
CLIENT_SECRET = st.secrets.get("NAVER_CLIENT_SECRET") or os.getenv("NAVER_CLIENT_SECRET")

class NaverAPI:
    def __init__(self, client_id, client_secret):
        self.headers = {
            "X-Naver-Client-Id": client_id,
            "X-Naver-Client-Secret": client_secret,
            "Content-Type": "application/json"
        }

    @st.cache_data(show_spinner="검색 트렌드 불러오는 중...")
    def get_datalab_trend(_self, keywords, start_date, end_date):
        url = "https://openapi.naver.com/v1/datalab/search"
        data_groups = [{"groupName": kw, "keywords": [kw]} for kw in keywords]
        body = {
            "startDate": start_date,
            "endDate": end_date,
            "timeUnit": "date",
            "keywordGroups": data_groups
        }
        res = requests.post(url, headers=_self.headers, data=json.dumps(body))
        if res.status_code == 200:
            result = res.json()
            dfs = []
            for group in result['results']:
                temp_df = pd.DataFrame(group['data'])
                temp_df['keyword'] = group['title']
                dfs.append(temp_df)
            return pd.concat(dfs).reset_index(drop=True) if dfs else pd.DataFrame()
        return pd.DataFrame()

    @st.cache_data(show_spinner="쇼핑 검색 데이터 불러오는 중...")
    def get_shopping_items(_self, query, display=100):
        url = f"https://openapi.naver.com/v1/search/shop.json?query={query}&display={display}"
        res = requests.get(url, headers=_self.headers)
        if res.status_code == 200:
            return pd.DataFrame(res.json()['items'])
        return pd.DataFrame()

    @st.cache_data(show_spinner="포스트 데이터(뉴스/블로그/카페) 불러오는 중...")
    def get_search_results(_self, category, query, display=100):
        # category: news, blog, cafearticle
        url = f"https://openapi.naver.com/v1/search/{category}.json?query={query}&display={display}"
        res = requests.get(url, headers=_self.headers)
        if res.status_code == 200:
            return pd.DataFrame(res.json()['items'])
        return pd.DataFrame()

    @st.cache_data(show_spinner="쇼핑 트렌드 불러오는 중...")
    def get_shopping_insight(_self, category_name, category_id, start_date, end_date):
        url = "https://openapi.naver.com/v1/datalab/shopping/categories"
        body = {
            "startDate": start_date,
            "endDate": end_date,
            "timeUnit": "date",
            "category": [{"name": category_name, "param": [category_id]}]
        }
        res = requests.post(url, headers=_self.headers, data=json.dumps(body))
        if res.status_code == 200:
            result = res.json()
            if result['results']:
                df = pd.DataFrame(result['results'][0]['data'])
                df['category'] = category_name
                return df
        return pd.DataFrame()

# 유틸리티 함수
def get_text_frequency(df, text_col):
    if df.empty or text_col not in df.columns:
        return pd.DataFrame()
    # HTML 태그 제거 및 단순 공백 분리
    all_text = " ".join(df[text_col].astype(str).tolist())
    import re
    clean_text = re.sub(r'<[^>]+>', '', all_text)
    words = clean_text.split()
    word_counts = pd.Series([w for w in words if len(w) > 1]).value_counts().head(30)
    return word_counts.reset_index().rename(columns={"index": "word", "count": "freq"})

def profile_data(df, name):
    st.subheader(f"📊 {name} 데이터 프로파일링")
    if df.empty:
        st.warning("데이터가 없습니다.")
        return
    
    col1, col2, col3 = st.columns(3)
    col1.metric("전체 행 수", df.shape[0])
    col2.metric("전체 열 수", df.shape[1])
    col3.metric("결측치 총합", df.isnull().sum().sum())
    
    st.write("**상세 정보**")
    prof_df = pd.DataFrame({
        "Type": df.dtypes.astype(str),
        "Non-Null": df.count(),
        "Nulls": df.isnull().sum(),
        "Unique": df.nunique()
    })
    st.table(prof_df)
    
    st.write("**기술 통계 (수치형)**")
    st.write(df.describe())

# 사이드바 설정
st.sidebar.title("🔍 검색 설정")
if not CLIENT_ID or not CLIENT_SECRET:
    st.sidebar.error("API 자격 증명이 설정되지 않았습니다. Streamlit Secrets 또는 .env 파일을 확인해주세요.")
    st.stop()

api = NaverAPI(CLIENT_ID, CLIENT_SECRET)

query_input = st.sidebar.text_input("분석 키워드 (쉼표로 구분)", value="선풍기, 핫팩, 버터떡")
keywords = [k.strip() for k in query_input.split(",") if k.strip()]

date_range = st.sidebar.date_input(
    "조회 기간",
    value=(datetime.now() - timedelta(days=180), datetime.now()),
    max_value=datetime.now()
)

if len(date_range) == 2:
    start_date = date_range[0].strftime("%Y-%m-%d")
    end_date = date_range[1].strftime("%Y-%m-%d")
else:
    start_date = date_range[0].strftime("%Y-%m-%d")
    end_date = start_date

display_count = st.sidebar.slider("수집 데이터 건수", 10, 100, 50)

st.sidebar.markdown("---")
st.sidebar.info("💡 실시간 API 호출을 통해 최신 데이터를 수집합니다.")

# 메인 화면 메트릭 및 로직
st.title("🚀 네이버 실시간 시장 동향 분석 대시보드")

if st.sidebar.button("데이터 분석 시작"):
    with st.spinner("네이버 API에서 데이터를 가져오는 중..."):
        # 데이터 수집
        df_trend = api.get_datalab_trend(keywords, start_date, end_date)
        
        # 첫 번째 키워드 기준으로 상세 검색
        main_kw = keywords[0]
        df_shop = api.get_shopping_items(main_kw, display=display_count)
        df_blog = api.get_search_results("blog", main_kw, display=display_count)
        df_cafe = api.get_search_results("cafearticle", main_kw, display=display_count)
        df_news = api.get_search_results("news", main_kw, display=display_count)
        
        # 저장 (세션 상태)
        st.session_state['df_trend'] = df_trend
        st.session_state['df_shop'] = df_shop
        st.session_state['df_blog'] = df_blog
        st.session_state['df_cafe'] = df_cafe
        st.session_state['df_news'] = df_news
        st.session_state['last_query'] = main_kw

# 데이터가 로드되었는지 확인
if 'df_trend' in st.session_state:
    tab1, tab2, tab3, tab4, tab5 = st.tabs(["📈 검색 트렌드", "🛒 쇼핑 분석", "📝 콘텐츠 분석", "📊 데이터 프로파일링", "📋 Raw Data"])
    
    with tab1:
        st.header(f"📅 검색어 트렌드: {', '.join(keywords)}")
        df = st.session_state['df_trend']
        if not df.empty:
            fig = px.line(df, x='period', y='ratio', color='keyword', 
                         title="기간별 상대 검색 비중 (Peak = 100)",
                         template="plotly_white")
            st.plotly_chart(fig, use_container_width=True)
        else:
            st.warning("트렌드 데이터를 불러올 수 없습니다.")

    with tab2:
        st.header(f"🛍️ 쇼핑 인사이트 ({st.session_state['last_query']})")
        df = st.session_state['df_shop']
        if not df.empty:
            # 가격 숫자 변환
            df['lprice'] = pd.to_numeric(df['lprice'], errors='coerce')
            
            c1, c2 = st.columns(2)
            with c1:
                st.subheader("최저가 분포")
                fig_hist = px.histogram(df, x="lprice", nbins=20, title="상품 최저가 분포",
                                        labels={"lprice": "최저가(원)"}, template="plotly_white")
                st.plotly_chart(fig_hist, use_container_width=True)
            
            with c2:
                st.subheader("카테고리 구성 (Treemap)")
                # 카테고리 계층 구조 생성
                cat_df = df.groupby(["category1", "category2", "category3"]).size().reset_index(name="count")
                fig_tree = px.treemap(cat_df, path=["category1", "category2", "category3"], values="count",
                                     title="상품 카테고리 계층 구조", template="plotly_white")
                st.plotly_chart(fig_tree, use_container_width=True)
            
            st.subheader("브랜드별 최저가 현황")
            brand_fig = px.box(df, x="brand", y="lprice", title="주요 브랜드별 가격 범위", template="plotly_white")
            st.plotly_chart(brand_fig, use_container_width=True)
        else:
            st.warning("쇼핑 검색 결과가 없습니다.")

    with tab3:
        st.header("📝 콘텐츠 소셜 반응 분석")
        c1, c2, c3 = st.columns(3)
        
        with c1:
            st.write("📰 뉴스 키워드 (Top 30)")
            freq_news = get_text_frequency(st.session_state['df_news'], "title")
            if not freq_news.empty:
                fig = px.bar(freq_news, x="freq", y="word", orientation='h', title="뉴스 제목 빈도", template="plotly_white")
                fig.update_layout(yaxis={'categoryorder':'total ascending'})
                st.plotly_chart(fig, use_container_width=True)
        
        with c2:
            st.write("🧪 블로그 키워드 (Top 30)")
            freq_blog = get_text_frequency(st.session_state['df_blog'], "title")
            if not freq_blog.empty:
                fig = px.bar(freq_blog, x="freq", y="word", orientation='h', title="블로그 제목 빈도", template="plotly_white")
                fig.update_layout(yaxis={'categoryorder':'total ascending'})
                st.plotly_chart(fig, use_container_width=True)
                
        with c3:
            st.write("☕ 카페 키워드 (Top 30)")
            freq_cafe = get_text_frequency(st.session_state['df_cafe'], "title")
            if not freq_cafe.empty:
                fig = px.bar(freq_cafe, x="freq", y="word", orientation='h', title="카페 제목 빈도", template="plotly_white")
                fig.update_layout(yaxis={'categoryorder':'total ascending'})
                st.plotly_chart(fig, use_container_width=True)

    with tab4:
        st.header("🔍 상세 데이터 프로파일링")
        target_df = st.selectbox("프로파일링할 데이터 선택", ["검색트렌드", "쇼핑검색", "뉴스", "블로그", "카페"])
        df_map = {
            "검색트렌드": st.session_state['df_trend'],
            "쇼핑검색": st.session_state['df_shop'],
            "뉴스": st.session_state['df_news'],
            "블로그": st.session_state['df_blog'],
            "카페": st.session_state['df_cafe']
        }
        profile_data(df_map[target_df], target_df)

    with tab5:
        st.header("📋 수집 데이터 원본")
        st.write("최근 검색어:", st.session_state['last_query'])
        for name, df in [("트렌드", st.session_state['df_trend']), 
                         ("쇼핑", st.session_state['df_shop']), 
                         ("뉴스", st.session_state['df_news'])]:
            with st.expander(f"{name} RAW DATA"):
                st.dataframe(df)

else:
    st.info("왼쪽 사이드바에서 키워드를 입력하고 '데이터 분석 시작' 버튼을 눌러주세요.")
    st.image("https://images.unsplash.com/photo-1551288049-bebda4e38f71?auto=format&fit=crop&q=80&w=1000", caption="네이버 API 통합 분석")
