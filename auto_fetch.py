import os
import time
import json
import sqlite3
import re
from dotenv import load_dotenv
from googleapiclient.discovery import build
from youtube_transcript_api import YouTubeTranscriptApi
from zhipuai import ZhipuAI

# ==========================================
# 🛑 网络与环境配置
# ==========================================
os.environ["HTTP_PROXY"] = "http://127.0.0.1:7897"
os.environ["HTTPS_PROXY"] = "http://127.0.0.1:7897"

load_dotenv()
YT_API_KEY = os.getenv("YOUTUBE_API_KEY")
ZHIPU_API_KEY = os.getenv("ZHIPUAI_API_KEY")

youtube = build('youtube', 'v3', developerKey=YT_API_KEY)
zhipu_client = ZhipuAI(api_key=ZHIPU_API_KEY)

# ==========================================
# 🎯 核心配置：前端分类与搜索关键词的映射矩阵
# ==========================================
# 这里的 Key 是前端显示的分类名，Value 是为了在 YouTube 搜出高质量内容的实际英文搜索词
SEARCH_TASKS = {
    "LLM": "Large Language Model tutorial",
    "RAG": "Retrieval-Augmented Generation AI tutorial",
    "提示词": "Prompt Engineering masterclass",
    "机器人": "AI Agent Robotics tutorial",
    "AI": "Artificial Intelligence future trends" 
}

# --- 核心逻辑 1：搜索并过滤高赞视频 ---
def get_high_quality_videos(query, max_results=10, min_engagement_rate=0.04):
    print(f"\n🔍 [搜索阶段] 正在 YouTube 检索关键词: '{query}'...")
    try:
        search_response = youtube.search().list(
            q=query, part='id,snippet', maxResults=max_results, type='video', order='viewCount'
        ).execute()
        
        video_ids = [item['id']['videoId'] for item in search_response['items']]
        if not video_ids:
            return []

        stats_response = youtube.videos().list(
            id=','.join(video_ids), part='statistics,snippet,contentDetails'
        ).execute()
        
        high_quality_list = []
        for item in stats_response['items']:
            v_id = item['id']
            title = item['snippet']['title']
            stats = item['statistics']
            
            view_count = int(stats.get('viewCount', 0))
            like_count = int(stats.get('likeCount', 0))
            comment_count = int(stats.get('commentCount', 0))
            duration = item['contentDetails']['duration'] 
            
            engagement_rate = (like_count + comment_count) / view_count if view_count > 0 else 0
            
            if engagement_rate >= min_engagement_rate and view_count > 3000: # 稍微放宽播放量限制以获取更多数据
                high_quality_list.append({
                    'id': v_id, 'title': title, 'duration': duration, 'view_count': view_count
                })
        print(f"✅ [过滤阶段] 筛选出 {len(high_quality_list)} 个高互动率视频。")
        return high_quality_list
    except Exception as e:
        print(f"❌ 搜索阶段异常: {e}")
        return []

# --- 核心逻辑 2：AI 摘要与强制分类 ---
def analyze_with_llm(video_title, text_content, target_category):
    print(f"🧠 [AI大脑] 正在抽取结构化数据，目标分类锁定为: [{target_category}]...")
    
    prompt = f"""
    你是一个资深的AI技术编辑。请根据以下视频标题和字幕内容，完成提取任务。
    原标题：{video_title}
    字幕内容：{text_content}
    
    任务要求：
    1. 总结出300字以内的核心摘要。
    2. 【极其重要】标签提取：该视频是通过关键词归类的，请你务必将 "{target_category}" 作为第一个主标签！你可以根据内容额外补充 1-2 个相关的英文或中文子标签。
    3. 评估该视频的技术层级（仅限从“小白”、“进阶”、“硬核”中选择一项）。
    4. 将视频原标题翻译成信达雅的中文标题。
    
    请严格按照以下 JSON 格式输出结果：
    {{"summary": "摘要", "tags": "{target_category},子标签1", "tech_level": "进阶", "cn_title": "中文翻译标题"}}
    """
    try:
        response = zhipu_client.chat.completions.create(
            model="glm-4-flash",
            messages=[{"role": "user", "content": prompt}],
            temperature=0.2 # 调低温度，保证输出格式的稳定性
        )
        return response.choices[0].message.content
    except Exception as e:
        print(f"❌ AI 分析失败: {e}")
        return None

def clean_ai_response(response_text):
    cleaned_text = response_text.replace("```json", "").replace("```", "").strip()
    try:
        return json.loads(cleaned_text)
    except json.JSONDecodeError as e:
        print(f"❌ JSON 解析失败: {e}")
        return None

def save_to_database(video_id, original_title, duration, ai_data):
    conn = sqlite3.connect('ai_resources.db')
    cursor = conn.cursor()
    # 注意这里加入了 IF NOT EXISTS 保护，后续跑批不会清空已有数据
    cursor.execute('''
        CREATE TABLE IF NOT EXISTS ai_analysis (
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            video_id TEXT UNIQUE,
            title TEXT,
            cn_title TEXT,
            duration TEXT,
            summary TEXT,
            tags TEXT,
            tech_level TEXT
        )
    ''')
    try:
        # 使用 IGNORE，如果抓取到数据库已有的视频（ID重复），则跳过，避免重复消耗 AI Token
        cursor.execute('''
            INSERT OR IGNORE INTO ai_analysis (video_id, title, cn_title, duration, summary, tags, tech_level)
            VALUES (?, ?, ?, ?, ?, ?, ?)
        ''', (
            video_id, original_title, ai_data.get('cn_title', original_title),
            duration, ai_data.get('summary', ''), ai_data.get('tags', ''), ai_data.get('tech_level', '小白')
        ))
        if cursor.rowcount > 0:
            print(f"💾 [数据层] 成功入库: {ai_data.get('cn_title')[:15]}...")
        else:
            print(f"⏭️ [数据层] 视频已存在数据库中，跳过。")
    except Exception as e:
        print(f"❌ 数据库写入失败: {e}")
    finally:
        conn.commit()
        conn.close()

def process_single_video(video_data, target_category):
    v_id = video_data['id']
    title = video_data['title']
    raw_duration = video_data['duration'].replace('PT', '')
    clean_duration = raw_duration.lower() 
    
    try:
        transcript_list = YouTubeTranscriptApi().fetch(v_id, languages=['en', 'zh-Hans'])
        full_text = " ".join([item.text for item in transcript_list])[:3000] # 截取前3000字符省token
        
        # 将明确的 target_category 传给大模型
        raw_ai_result = analyze_with_llm(title, full_text, target_category)
        if not raw_ai_result: return False, "AI 接口未响应"
            
        parsed_data = clean_ai_response(raw_ai_result)
        if not parsed_data: return False, "JSON 解析异常"
            
        save_to_database(v_id, title, clean_duration, parsed_data)
        return True, "成功"
    except Exception as e:
        short_error = str(e).split('\n')[0]
        print(f"⚠️ [跳过] 字幕获取失败或其它错误: {short_error}")
        return False, short_error


# ==========================================
# 🚀 自动化跑批总控引擎
# ==========================================
if __name__ == "__main__":
    print(f"🚀 === 启动 LearnAI 全局数据跑批引擎 ===")
    print(f"📁 计划抓取分类: {list(SEARCH_TASKS.keys())}\n")
    
    global_success = 0
    
    # 遍历任务大纲
    for category, query in SEARCH_TASKS.items():
        print("="*60)
        print(f"🌐 开始执行任务分块: 【{category}】")
        print("="*60)
        
        # 每个分类抓取最多 15 个结果进行过滤
        targets = get_high_quality_videos(query, max_results=15, min_engagement_rate=0.03)
        
        for video in targets:
            # 传入 category，强制大模型打上对应的标签
            is_success, _ = process_single_video(video, category)
            if is_success:
                global_success += 1
                
            time.sleep(1.5) # 保护性延时，防止触发 YouTube/大模型并发限制
            
        print(f"✅ 【{category}】分类跑批完毕，休息 5 秒进入下一分类...\n")
        time.sleep(5) 
        
    print("="*60)
    print(f"🎉 === 全局跑批任务圆满结束！共计新增/验证了 {global_success} 条内容 ===")
    print("👉 提示: 现在可以刷新你的 Streamlit 页面，看看各个分类下是不是都充满数据了！")