import os
import json
import sqlite3
from dotenv import load_dotenv
from youtube_transcript_api import YouTubeTranscriptApi
from zhipuai import ZhipuAI

# 1. 加载环境变量 (读取 .env 文件里的 API Key)
load_dotenv()
ZHIPUAI_API_KEY = os.getenv("ZHIPUAI_API_KEY")

VIDEO_ID = "Y4VMpEdK29c"

def get_video_transcript(video_id):
    """抓取并清洗字幕数据"""
    print(f"🔄 正在抓取视频 {video_id} 的字幕...")
    try:
        transcript_list = YouTubeTranscriptApi().fetch(video_id, languages=['en', 'zh-Hans'])
        
        # ✅ 正确的代码（通过 .text 访问对象的属性）：
        full_text = " ".join([item.text for item in transcript_list])
        
        # 截取前 4000 个字符，防止过度消耗 Token 或超出模型上限
        clean_text = full_text[:4000] 
        print(f"✅ 字幕抓取与清洗完成，截取字数: {len(clean_text)}")
        return clean_text
    except Exception as e:
        print(f"❌ 抓取失败: {e}")
        return None

def analyze_with_llm(text_content):
    """调用智谱 AI 生成摘要与标签"""
    print("🧠 正在调用智谱大模型进行分析...")
    client = ZhipuAI(api_key=ZHIPUAI_API_KEY)
    
    # 【Prompt 工程核心】：强制要求大模型返回 JSON 格式，方便后续存入数据库
    prompt = f"""
    你是一个资深的AI技术编辑。请根据以下视频字幕内容，完成提取任务。
    
    任务要求：
    1. 总结出300字以内的核心摘要。
    2. 提取出1到3个核心技术标签（以逗号分隔）。
    3. 评估该视频的技术层级（仅限从“小白”、“进阶”、“硬核”中选择一项）。
    
    字幕内容：
    {text_content}
    
    请严格按照以下 JSON 格式输出结果，不要包含任何其他多余的解释性文字，也不要有 Markdown 代码块标记（如 ```json）：
    {{"summary": "你的摘要内容", "tags": "标签1,标签2", "tech_level": "进阶"}}
    """
    
    try:
        response = client.chat.completions.create(
            model="glm-4-flash", # MVP 推荐使用 flash 版本，响应快
            messages=[
                {"role": "user", "content": prompt}
            ],
            temperature=0.3 # 降低温度值，保证 JSON 格式输出的稳定性
        )
        return response.choices[0].message.content
    except Exception as e:
        print(f"❌ AI 分析失败: {e}")
        return None

def clean_ai_response(response_text):
    """清洗 AI 返回的 Markdown 标记，并转换为 Python 字典"""
    print("🧹 正在清洗并解析 AI 数据...")
    # 暴力替换掉可能出现的 Markdown 标记，并去掉首尾多余空格/换行
    cleaned_text = response_text.replace("```json", "").replace("```", "").strip()
    
    try:
        # 将纯净的 JSON 字符串反序列化为 Python 字典
        data_dict = json.loads(cleaned_text)
        return data_dict
    except json.JSONDecodeError as e:
        print(f"❌ JSON 解析失败，可能是 AI 输出了非标准格式。错误信息: {e}")
        return None

def save_to_database(video_id, ai_data):
    """初始化数据库并保存结果"""
    print("💾 正在将数据存入 SQLite 数据库...")
    # 连接到本地数据库文件（如果不存在会自动创建）
    conn = sqlite3.connect('ai_resources.db')
    cursor = conn.cursor()
    
    # 1. 创建 AI 处理结果表 (如果还不存在的话)
    cursor.execute('''
        CREATE TABLE IF NOT EXISTS ai_analysis (
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            video_id TEXT UNIQUE, -- 唯一索引，防止同一个视频重复插入
            summary TEXT,
            tags TEXT,
            tech_level TEXT
        )
    ''')
    
    # 2. 插入或更新数据 (使用 REPLACE INTO 避免重复主键报错)
    try:
        cursor.execute('''
            REPLACE INTO ai_analysis (video_id, summary, tags, tech_level)
            VALUES (?, ?, ?, ?)
        ''', (
            video_id, 
            ai_data.get('summary', ''), 
            ai_data.get('tags', ''), 
            ai_data.get('tech_level', '')
        ))
        conn.commit()
        print(f"✅ 视频 {video_id} 的 AI 分析数据已成功落库！")
    except Exception as e:
        print(f"❌ 数据库写入失败: {e}")
    finally:
        conn.close()


# --- 💥 更新后的主程序运行逻辑 ---
if __name__ == "__main__":
    VIDEO_ID = "Y4VMpEdK29c"
    
    # 1. 抓取与清洗字幕
    transcript_text = get_video_transcript(VIDEO_ID)
    
    if transcript_text:
        # 2. 调用大模型
        raw_ai_result = analyze_with_llm(transcript_text)
        
        if raw_ai_result:
            # 3. 清洗 Markdown 标记并转为字典
            parsed_data = clean_ai_response(raw_ai_result)
            
            if parsed_data:
                print("\n✨ 清洗后的纯粹 Python 字典数据：", parsed_data)
                # 4. 存入数据库
                save_to_database(VIDEO_ID, parsed_data)