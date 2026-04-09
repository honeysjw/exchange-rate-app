import streamlit as st
import pandas as pd
import requests
from bs4 import BeautifulSoup
import plotly.graph_objects as go
import plotly.express as px
from datetime import datetime, timedelta
import urllib3
from io import StringIO  # ✅ 에러 해결을 위해 추가된 모듈

# SSL 인증서 경고 메시지 숨기기
urllib3.disable_warnings(urllib3.exceptions.InsecureRequestWarning)

# 페이지 설정
st.set_page_config(page_title="환율 상관성 분석 대시보드", layout="wide")
st.title("📈 환율 1개월 데이터 분석 (원/달러, 원/엔, 엔/달러)")
st.markdown("네이버 증권 데이터를 기반으로 최근 1개월간의 환율 변동과 상관관계를 분석합니다.")

# 네이버 증권 환율 크롤링 함수
@st.cache_data
def get_exchange_rate(code, pages=2):
    headers = {'User-agent': 'Mozilla/5.0'}
    df_list = []
    
    for page in range(1, pages + 1):
        url = f"https://finance.naver.com/marketindex/exchangeDailyQuote.naver?marketindexCd={code}&page={page}"
        response = requests.get(url, headers=headers, verify=False)
        soup = BeautifulSoup(response.text, 'lxml')
        
        # HTML 테이블 찾기
        table = soup.find('table', {'class': 'tbl_exchange'})
        if table:
            # ✅ 해결 방법: str(table)을 StringIO로 감싸서 Pandas 최신 버전 에러 방지
            html_string = str(table)
            df = pd.read_html(StringIO(html_string))[0]
            df_list.append(df)
            
    if not df_list:
        return None

    # 데이터 병합 및 전처리
    result = pd.concat(df_list, ignore_index=True)
    result = result[['날짜', '매매기준율']].dropna()
    result.columns = ['Date', code]
    
    # 날짜 형식 변환 및 쉼표 제거 후 숫자로 변환
    result['Date'] = pd.to_datetime(result['Date'], format='%Y.%m.%d')
    result[code] = result[code].astype(str).str.replace(',', '').astype(float)
    
    return result

# 데이터 로드 및 전처리
with st.spinner("네이버 증권에서 데이터를 가져오는 중입니다..."):
    # FX_USDKRW: 원/달러, FX_JPYKRW: 원/엔(100엔당)
    df_usd_krw = get_exchange_rate('FX_USDKRW')
    df_jpy_krw = get_exchange_rate('FX_JPYKRW')

    if df_usd_krw is not None and df_jpy_krw is not None:
        # 데이터 병합
        df = pd.merge(df_usd_krw, df_jpy_krw, on='Date', how='inner')
        
        # 엔/달러(USD/JPY) 계산 = (원/달러) / (원/100엔 / 100)
        df['USD/JPY'] = df['FX_USDKRW'] / (df['FX_JPYKRW'] / 100)
        
        # 컬럼명 직관적으로 변경
        df.rename(columns={'FX_USDKRW': 'USD/KRW (원/달러)', 'FX_JPYKRW': 'JPY(100)/KRW (원/100엔)'}, inplace=True)
        
        # 최근 1개월(30일) 데이터만 필터링
        one_month_ago = df['Date'].max() - timedelta(days=30)
        df = df[df['Date'] >= one_month_ago].sort_values('Date').reset_index(drop=True)
        
        # 인덱스를 Date로 설정
        df.set_index('Date', inplace=True)

        # 1. 환율 추이 그래프 (정규화 / Base 100)
        st.subheader("📊 최근 1개월 환율 변동 추이 (비교 그래프)")
        st.markdown("단위가 서로 다른 환율들을 한눈에 비교하기 위해 **첫 날을 100으로 맞춘 지수(Index)** 그래프입니다.")

        # 기준점 100으로 정규화 (Percentage Change)
        df_normalized = (df / df.iloc[0]) * 100

        fig_line = px.line(df_normalized, x=df_normalized.index, y=df_normalized.columns,
                           labels={'value': '변동 지수 (시작일=100)', 'variable': '환율 구분', 'Date': '날짜'})
        fig_line.update_traces(mode='lines+markers')
        st.plotly_chart(fig_line, use_container_width=True)

        # 원본 데이터 확인 (옵션)
        with st.expander("원본 데이터 보기 (실제 환율)"):
            st.dataframe(df.style.format("{:.2f}"))

        # 2. 상관관계 분석
        st.subheader("🔗 환율 간 상관성 분석 (Correlation)")
        st.markdown("""
        * **1에 가까울수록:** 두 환율이 같은 방향으로 강하게 움직임 (양의 상관관계)
        * **-1에 가까울수록:** 두 환율이 반대 방향으로 강하게 움직임 (음의 상관관계)
        * **0에 가까울수록:** 서로 연관성이 적음
        """)

        # 상관계수 계산
        corr_matrix = df.corr()

        col1, col2 = st.columns(2)

        with col1:
            st.write("📌 **상관계수 표**")
            st.dataframe(corr_matrix.style.background_gradient(cmap='coolwarm', axis=None).format("{:.3f}"))

        with col2:
            st.write("📌 **상관관계 히트맵 (Heatmap)**")
            fig_heatmap = px.imshow(corr_matrix, 
                                    text_auto=".2f", 
                                    aspect="auto", 
                                    color_continuous_scale='RdBu_r',
                                    zmin=-1, zmax=1)
            st.plotly_chart(fig_heatmap, use_container_width=True)
    else:
        st.error("데이터를 가져오는 데 실패했습니다. 인터넷 연결이나 사이트 상태를 확인해 주세요.")