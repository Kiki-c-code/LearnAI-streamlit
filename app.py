import streamlit as st
import sqlite3
import pandas as pd
import re

# ==========================================
# 1. 页面基础配置 & 状态机初始化
# ==========================================
st.set_page_config(page_title="LearnAI - AI 资源聚合平台", page_icon="🚀", layout="wide", initial_sidebar_state="collapsed")

if 'page_view' not in st.session_state:
    st.session_state.page_view = 'home'  
if 'current_category' not in st.session_state:
    st.session_state.current_category = '全部'
if 'search_query' not in st.session_state:
    st.session_state.search_query = ''

# 隐藏侧边栏的 CSS Hack 
st.markdown("""
    <style>
        [data-testid="collapsedControl"] {display: none;}
        #MainMenu {visibility: hidden;}
    </style>
""", unsafe_allow_html=True)


# ==========================================
# 2. 数据库与数据加载逻辑
# ==========================================
def init_db():
    conn = sqlite3.connect('ai_resources.db')
    c = conn.cursor()
    c.execute('CREATE TABLE IF NOT EXISTS favorites (video_id TEXT UNIQUE)')
    c.execute('CREATE TABLE IF NOT EXISTS history (id INTEGER PRIMARY KEY AUTOINCREMENT, video_id TEXT, viewed_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP)')
    conn.commit()
    conn.close()

init_db()

@st.cache_data(ttl=60) 
def load_data():
    try:
        conn = sqlite3.connect('ai_resources.db')
        df = pd.read_sql_query("SELECT * FROM ai_analysis", conn)
        conn.close()
        return df
    except:
        return pd.DataFrame()

def get_favorites():
    conn = sqlite3.connect('ai_resources.db')
    df = pd.read_sql_query("SELECT video_id FROM favorites", conn)
    conn.close()
    return df['video_id'].tolist()

def get_history():
    conn = sqlite3.connect('ai_resources.db')
    df = pd.read_sql_query("SELECT video_id FROM history ORDER BY viewed_at DESC", conn)
    conn.close()
    return df['video_id'].drop_duplicates().tolist()

def toggle_favorite(video_id):
    conn = sqlite3.connect('ai_resources.db')
    c = conn.cursor()
    c.execute("SELECT video_id FROM favorites WHERE video_id=?", (video_id,))
    if c.fetchone():
        c.execute("DELETE FROM favorites WHERE video_id=?", (video_id,))
        st.toast("💔 取消收藏")
    else:
        c.execute("INSERT INTO favorites (video_id) VALUES (?)", (video_id,))
        st.toast("⭐ 成功加入我的收藏！")
    conn.commit()
    conn.close()

def prepare_play(video_id):
    conn = sqlite3.connect('ai_resources.db')
    c = conn.cursor()
    c.execute("INSERT INTO history (video_id) VALUES (?)", (video_id,))
    conn.commit()
    conn.close()
    st.session_state[f"ready_{video_id}"] = True
    st.toast("🕒 已收录至浏览历史！")

df_resources = load_data()
fav_list = get_favorites()
history_list = get_history()


# ==========================================
# 3. 核心 UI 组件
# ==========================================

def trigger_search():
    st.session_state.page_view = 'list'
    st.session_state.current_category = '全部'

def go_category(cat):
    st.session_state.page_view = 'list'
    st.session_state.current_category = cat

def render_top_nav():
    # 稍微调整了列的比例，容纳4个元素
    col_logo, col_search, col_user, col_admin = st.columns([1.5, 4, 1.5, 1.5], gap="medium")
    
    with col_logo:
        if st.button("🚀 LearnAI", use_container_width=True):
            st.session_state.page_view = 'home'
            st.session_state.search_query = ''
            st.rerun()
            
    with col_search:
        st.text_input(
            "搜索框", 
            placeholder="🔍 搜索视频、标签或作者 (按回车键搜索)...", 
            label_visibility="collapsed",
            key="search_query",
            on_change=trigger_search
        )
        
    with col_user:
        if st.session_state.page_view == 'user':
            if st.button("🏠 返回首页", use_container_width=True):
                st.session_state.page_view = 'home'
                st.rerun()
        else:
            if st.button("👤 个人中心", use_container_width=True):
                st.session_state.page_view = 'user'
                st.rerun()
                
    with col_admin:
        # 新增：数据看板入口
        if st.button("📈 数据看板", use_container_width=True):
            st.session_state.page_view = 'dashboard'
            st.rerun()
            
    st.divider()

def render_grid_card(row, key_prefix="grid_"):
    st.image(f"https://img.youtube.com/vi/{row['video_id']}/hqdefault.jpg", use_container_width=True)
    st.markdown(f"**{row['cn_title'][:20]}...**")
    st.caption(f"{str(row['summary'])[:30]}...")
    
    # 【修复】：把这里改成和列表页一样的双击解锁原地跳转逻辑
    if st.session_state.get(f"ready_{row['video_id']}"):
        st.link_button("👉 前往 YouTube", f"https://www.youtube.com/watch?v={row['video_id']}", use_container_width=True)
    else:
        st.button("▶️ 播放", key=f"{key_prefix}play_{row['video_id']}", on_click=prepare_play, args=(row['video_id'],), use_container_width=True)

def render_list_card(row, is_favorited, key_prefix="list_"):
    card_col1, card_col2 = st.columns([2, 5]) 
    with card_col1:
        st.image(f"https://img.youtube.com/vi/{row['video_id']}/hqdefault.jpg", use_container_width=True)
        
    with card_col2:
        st.markdown(f"#### {row['cn_title']}")
        level = row.get('tech_level', '小白')
        color = "#4CAF50" if level == "小白" else "#FF9800" if level == "进阶" else "#F44336"
        
        st.markdown(f"<div style='font-size: 0.85em; color: #555; margin-bottom: 8px;'>"
                    f"⏱️ {row['duration']} &nbsp; | &nbsp; "
                    f"<span style='color: {color}; border: 1px solid {color}; padding: 1px 4px; border-radius: 4px;'>{level}</span>"
                    f"</div>", unsafe_allow_html=True)
        
        st.write(row['summary'])
        
        tags_html = "".join([f"<span style='background-color: #f0f2f6; padding: 3px 10px; border-radius: 12px; font-size: 0.8em; margin-right: 6px;'>{tag.strip()}</span>" for tag in str(row['tags']).split(',') if tag.strip()])
        st.markdown(f"<div style='margin-bottom: 10px;'>{tags_html}</div>", unsafe_allow_html=True)
        
        btn_col1, btn_col2, _ = st.columns([3, 2, 5])
        with btn_col1:
            if st.session_state.get(f"ready_{row['video_id']}"):
                st.link_button("👉 前往 YouTube", f"https://www.youtube.com/watch?v={row['video_id']}", use_container_width=True)
            else:
                st.button("▶️ 去观看", key=f"{key_prefix}play_{row['video_id']}", on_click=prepare_play, args=(row['video_id'],), use_container_width=True)
        with btn_col2:
            btn_label = "⭐ 已收藏" if is_favorited else "☆ 收藏"
            st.button(btn_label, key=f"{key_prefix}fav_{row['video_id']}", on_click=toggle_favorite, args=(row['video_id'],), use_container_width=True)
    st.divider()


# ==========================================
# 4. 视图渲染逻辑 (Views)
# ==========================================

def view_home():
    if df_resources.empty:
        st.warning("数据库为空，请先运行爬虫抓取数据。")
        return

    st.markdown("### 🔥 热门推荐")
    top_videos = df_resources.head(3) 
    if len(top_videos) >= 3:
        tabs = st.tabs([f"推荐 {i+1}" for i in range(3)])
        for i, tab in enumerate(tabs):
            with tab:
                row = top_videos.iloc[i]
                hero_col1, hero_col2 = st.columns([6, 4])
                with hero_col1:
                    st.image(f"https://img.youtube.com/vi/{row['video_id']}/hqdefault.jpg", use_container_width=True)
                with hero_col2:
                    st.subheader(row['cn_title'])
                    st.write(row['summary'])
                    st.caption(f"标签: {row['tags']}")
                    
                    # 【修复】：大屏推荐同样引入双击解锁逻辑
                    if st.session_state.get(f"ready_{row['video_id']}"):
                        st.link_button("👉 前往 YouTube", f"https://www.youtube.com/watch?v={row['video_id']}")
                    else:
                        st.button("🔥 立即探索", key=f"hero_play_{row['video_id']}", on_click=prepare_play, args=(row['video_id'],))
                        
    st.markdown("<br><br>", unsafe_allow_html=True)

    categories = ["LLM", "RAG", "提示词"] 
    for cat in categories:
        col_title, col_more = st.columns([9, 1])
        with col_title:
            st.markdown(f"#### 🏷️ {cat} 专区")
        with col_more:
            st.button("更多 >", key=f"more_{cat}", on_click=go_category, args=(cat,))
            
        cat_df = df_resources[df_resources['tags'].str.contains(cat, case=False, na=False)].head(4)
        if not cat_df.empty:
            cols = st.columns(4)
            for i, (_, row) in enumerate(cat_df.iterrows()):
                with cols[i]:
                    render_grid_card(row, key_prefix=f"grid_{cat}_")
        else:
            st.caption("该分类下暂无视频。")
        st.markdown("<br>", unsafe_allow_html=True)

def view_list():
    st.markdown("### 🗂️ 资源检索库")
    
    category_options = ["全部", "AI", "LLM", "RAG", "提示词", "机器人"]
    
    # 【修复 Issue 1】: 优化状态赋值，处理用户点击取消当前标签时返回 None 的情况
    selected_cat = st.pills("细分领域", category_options, default=st.session_state.current_category)
    if selected_cat is None:
        selected_cat = "全部"
    st.session_state.current_category = selected_cat 
    
    # 【修复 Issue 2】: 将 st.radio 升级为 st.pills，支持二次点击取消（反选）
    sort_by = st.pills("排序", ["最新", "时长"])
    
    duration_filter = "全部"
    if sort_by == "时长":
        # 【修复 Issue 3】: 时长区间同样升级为 st.pills
        duration_val = st.pills("时长区间", ["10分钟以内", "10-30分钟", "30-60分钟", "60分钟以上"])
        if duration_val is not None:
            duration_filter = duration_val

    st.markdown("---")

    filtered_df = df_resources.copy()
    if not filtered_df.empty:
        # 1. 搜索过滤
        if st.session_state.search_query:
            q = st.session_state.search_query
            st.info(f"🔍 正在展示与 **'{q}'** 相关的搜索结果...")
            filtered_df = filtered_df[
                filtered_df['cn_title'].str.contains(q, case=False, na=False) |
                filtered_df['summary'].str.contains(q, case=False, na=False) |
                filtered_df['tags'].str.contains(q, case=False, na=False)
            ]
        
        # 2. 分类过滤
        if selected_cat != "全部": 
            filtered_df = filtered_df[filtered_df['tags'].str.contains(selected_cat, case=False, na=False)]
            
        # 3. 排序与时长过滤
        if sort_by == "最新": 
            filtered_df = filtered_df.iloc[::-1]
        elif sort_by == "时长":
            def check_duration(d_str):
                m = re.search(r'(\d+)m', str(d_str))
                if m:
                    mins = int(m.group(1))
                    if duration_filter == "10分钟以内" and mins <= 10: return True
                    if duration_filter == "10-30分钟" and 10 < mins <= 30: return True
                    if duration_filter == "30-60分钟" and 30 < mins <= 60: return True
                    if duration_filter == "60分钟以上" and mins > 60: return True
                return duration_filter == "全部"
            
            filtered_df = filtered_df[filtered_df['duration'].apply(check_duration)]
            
            # 如果只点了时长排序，没点区间，则对当前列表按时长排序展示
            if duration_filter == "全部":
                # 为了防止存在非标准字符，转换为数值再排序（容错处理）
                filtered_df['duration_num'] = filtered_df['duration'].str.extract(r'(\d+)').astype(float)
                filtered_df = filtered_df.sort_values(by='duration_num').drop(columns=['duration_num'])

    if not filtered_df.empty:
        for _, row in filtered_df.iterrows():
            render_list_card(row, is_favorited=(row['video_id'] in fav_list), key_prefix="list_")
    else:
        st.warning("📭 当前分类或搜索词下没有找到视频，换个词试试吧！")

def view_user():
    st.markdown("## 👤 个人知识库")
    tab_fav, tab_history = st.tabs(["⭐ 我的收藏", "🕒 浏览历史"])
    
    with tab_fav:
        fav_df = df_resources[df_resources['video_id'].isin(fav_list)]
        if not fav_df.empty:
            st.success(f"你共收藏了 {len(fav_df)} 个高质量视频！")
            for _, row in fav_df.iterrows():
                render_list_card(row, is_favorited=True, key_prefix="fav_tab_")
        else:
            st.info("你还没有收藏任何视频，快去首页逛逛吧！")
            
    with tab_history:
        hist_df = df_resources[df_resources['video_id'].isin(history_list)]
        if not hist_df.empty:
            hist_df['video_id'] = pd.Categorical(hist_df['video_id'], categories=history_list, ordered=True)
            hist_df = hist_df.sort_values('video_id')
            st.success(f"你最近浏览了 {len(hist_df)} 个视频！")
            for _, row in hist_df.iterrows():
                render_list_card(row, is_favorited=(row['video_id'] in fav_list), key_prefix="hist_tab_")
        else:
            st.info("暂无浏览记录，点击视频即可留下足迹。")

def view_dashboard():
    """对应 Phase 5: 平台数据看板"""
    st.markdown("## 📈 平台运营数据看板")
    st.caption("基于用户埋点与后台自动化抓取的实时数据监控")
    
    conn = sqlite3.connect('ai_resources.db')
    
    # --- 1. 核心业务指标查询 ---
    try:
        total_videos = pd.read_sql_query("SELECT COUNT(*) as cnt FROM ai_analysis", conn).iloc[0]['cnt']
        total_views = pd.read_sql_query("SELECT COUNT(*) as cnt FROM history", conn).iloc[0]['cnt']
        total_favs = pd.read_sql_query("SELECT COUNT(*) as cnt FROM favorites", conn).iloc[0]['cnt']
    except:
        total_videos, total_views, total_favs = 0, 0, 0

    col1, col2, col3 = st.columns(3)
    # 使用 metric 组件展示 KPI，如果配合之前的历史记录还可以做增长率分析（这里展示静态总量）
    col1.metric(label="📦 资源库总容量", value=f"{total_videos} 个视频")
    col2.metric(label="👀 用户累计点击播放", value=f"{total_views} 次")
    col3.metric(label="⭐ 全站累计收藏", value=f"{total_favs} 次")
    
    st.markdown("---")
    
    # --- 2. 标签与生态分布分析 ---
    st.markdown("### 🔥 资源生态分布 (TOP 10 领域)")
    
    df = pd.read_sql_query("SELECT tags FROM ai_analysis", conn)
    conn.close()
    
    if not df.empty:
        # 数据清洗：将 tags 列中逗号分隔的字符串拆分，并统计各个标签出现的次数
        # 例如："LLM, 提示词", "LLM" -> 变成独立的 "LLM", "提示词", "LLM"
        all_tags = df['tags'].str.split(',').explode().str.strip()
        all_tags = all_tags[all_tags != ''] # 剔除空标签
        
        if not all_tags.empty:
            tag_counts = all_tags.value_counts().head(10)
            
            # 使用 Streamlit 原生柱状图进行展示
            st.bar_chart(tag_counts, color="#FF4B4B")
        else:
            st.info("当前资源尚未生成有效标签。")
    else:
        st.warning("暂无数据，请先运行后台跑批脚本抓取数据。")

# ==========================================
# 5. 主程序执行入口
# ==========================================
render_top_nav()

if st.session_state.page_view == 'home':
    view_home()
elif st.session_state.page_view == 'list':
    view_list()
elif st.session_state.page_view == 'user':
    view_user()
elif st.session_state.page_view == 'dashboard': # 新增这一行
    view_dashboard()                            # 新增这一行