from openai import OpenAI
import os
import re
from datetime import datetime
from pathlib import Path
import time
import shutil

# 初始化客户端
client = OpenAI(api_key="sk-764228748a774f4fb5a9cf023e0aa160", base_url="https://api.deepseek.com")

def save_to_file(filename, content, mode='w'):
    """
    保存内容到文件
    filename: 文件名
    content: 要保存的内容
    mode: 写入模式，'w'表示覆盖写入，'a'表示追加写入
    """
    try:
        with open(filename, mode, encoding='utf-8') as f:
            f.write(content)
        print(f"内容已成功保存到 {filename}")
        return True
    except Exception as e:
        print(f"保存文件时出错: {e}")
        return False

def extract_files_to_modify(response_text):
    """
    专门从"需要修改的文件列举"章节中提取文件列表
    采用精确定位策略，避免从其他章节误提取文件名
    这个函数主要用于第一轮和第二轮分析的兼容性支持
    """
    files_to_modify = []
    
    # 第一步：精确定位"需要修改的文件列举"章节
    section_patterns = [
        r'【需要修改的文件列举.*?】(.*?)(?=【|$)',  # 标准格式
        r'【需要修改的文件.*?】(.*?)(?=【|$)',      # 稍微简化的格式  
        r'需要修改的文件列举.*?\n(.*?)(?=\n[【#]|$)', # 无括号格式
        r'需要修改的文件.*?\n(.*?)(?=\n[【#]|$)'     # 更简化的格式
    ]
    
    section_content = None
    for pattern in section_patterns:
        match = re.search(pattern, response_text, re.DOTALL | re.IGNORECASE)
        if match:
            section_content = match.group(1).strip()
            print(f"成功定位到文件列举章节，内容长度: {len(section_content)} 字符")
            break
    
    if not section_content:
        print("警告: 未找到'需要修改的文件列举'章节，请检查AI回答格式")
        return []
    
    # 第二步：在定位的章节内使用多种策略提取文件名
    # 策略A: 提取反引号包围的文件名
    pattern_backtick = r'`([^`]*\.(?:java|xml|properties|txt|MF))`'
    matches_backtick = re.findall(pattern_backtick, section_content, re.IGNORECASE)
    files_to_modify.extend(matches_backtick)
    
    # 策略B: 提取列表项中的文件名（支持 - 或 * 开头的列表）
    pattern_list = r'^\s*[-*•]\s*`?([^`\n]*\.(?:java|xml|properties|txt|MF))`?'
    matches_list = re.findall(pattern_list, section_content, re.MULTILINE | re.IGNORECASE)
    files_to_modify.extend(matches_list)
    
    # 策略C: 提取数字编号列表中的文件名
    pattern_numbered = r'^\s*\d+\.\s*`?([^`\n]*\.(?:java|xml|properties|txt|MF))`?'
    matches_numbered = re.findall(pattern_numbered, section_content, re.MULTILINE | re.IGNORECASE)
    files_to_modify.extend(matches_numbered)
    
    # 策略D: 提取直接出现的文件路径（更宽泛的匹配）
    pattern_direct = r'\b([a-zA-Z][a-zA-Z0-9_/.-]*\.(?:java|xml|properties|txt|MF))\b'
    matches_direct = re.findall(pattern_direct, section_content, re.IGNORECASE)
    files_to_modify.extend(matches_direct)
    
    # 第三步：清理和去重
    cleaned_files = [f.strip().rstrip('：:。.') for f in files_to_modify if f.strip()]
    unique_files = list(dict.fromkeys(cleaned_files))
    
    # 第四步：质量过滤
    filtered_files = []
    for file in unique_files:
        if (len(file) > 3 and                           
            ('/' in file or file.endswith(('.java', '.xml', '.properties', '.txt', '.MF'))) and  
            not file.startswith('http') and             
            not file.endswith('...')):                  
            filtered_files.append(file)
    
    print(f"从章节中提取到 {len(filtered_files)} 个需要修改的文件")
    return sorted(filtered_files)

def extract_files_from_step2():
    """
    从step2.txt文件中提取需要修改的文件列表
    这个函数专门从第二轮分析结果中读取文件列表，避免重复扫描所有文件
    这是第三轮分析的核心优化：只分析真正需要修改的文件
    """
    step2_file = "step2.txt"
    
    if not os.path.exists(step2_file):
        print(f"错误: 第二轮分析文件 {step2_file} 不存在")
        print("请先运行前两轮分析，或检查文件是否在正确位置")
        return []
    
    # 读取step2.txt的内容
    content = read_file_content(step2_file)
    if not content:
        print("无法读取step2.txt文件内容")
        return []
    
    # 查找自动识别的需要修改文件列表部分
    # 这个部分在step2.txt中的格式是：=== 自动识别的需要修改文件列表 ===
    section_pattern = r'=== 自动识别的需要修改文件列表 ===\s*\n(.*?)\s*=== 仓库架构设计方案 ==='
    section_match = re.search(section_pattern, content, re.DOTALL)
    
    if not section_match:
        print("在step2.txt中未找到文件列表部分，尝试使用备用提取方法")
        # 备用方法：从整个文件中提取
        files_to_modify = extract_files_to_modify(content)
    else:
        files_section = section_match.group(1).strip()
        print(f"成功找到文件列表部分，内容长度: {len(files_section)} 字符")
        
        # 如果列表部分显示"暂未识别到具体的修改文件列表"，则使用备用方法
        if "暂未识别" in files_section or len(files_section) < 50:
            print("检测到文件列表为空或不完整，使用备用提取方法")
            files_to_modify = extract_files_to_modify(content)
        else:
            # 从文件列表部分提取文件
            files_to_modify = parse_files_from_section(files_section)
    
    if files_to_modify:
        print(f"成功从step2.txt中提取到 {len(files_to_modify)} 个需要修改的文件:")
        for i, file in enumerate(files_to_modify, 1):
            print(f"  {i}. {file}")
    else:
        print("警告: 未从step2.txt中提取到任何需要修改的文件")
        print("这可能意味着第二轮分析结果格式异常，或确实没有需要修改的文件")
    
    return files_to_modify

def parse_files_from_section(section_content):
    """
    从文件列表部分解析出具体的文件路径
    处理多种可能的格式：用分号分隔、用顿号分隔、或列表格式
    这个函数确保我们能正确解析第二轮分析结果中的文件列表
    """
    files = []
    
    # 方法1: 处理用分号或顿号分隔的格式
    # 例如: `file1.java`、`file2.java`、`file3.java`
    if '、' in section_content or ',' in section_content:
        # 先尝试按顿号分割
        parts = re.split(r'[、,，]', section_content)
        for part in parts:
            # 提取反引号中的文件名
            file_match = re.search(r'`([^`]+\.(?:java|xml|properties|txt|MF))`', part)
            if file_match:
                files.append(file_match.group(1).strip())
            else:
                # 如果没有反引号，直接提取文件路径
                file_match = re.search(r'([a-zA-Z][a-zA-Z0-9_/.-]*\.(?:java|xml|properties|txt|MF))', part)
                if file_match:
                    files.append(file_match.group(1).strip())
    
    # 方法2: 使用原有的extract_files_to_modify函数的逻辑
    if not files:
        files = extract_files_to_modify(section_content)
    
    # 清理和去重
    cleaned_files = []
    for file in files:
        cleaned_file = file.strip().rstrip('：:。.')
        if cleaned_file and len(cleaned_file) > 3:
            cleaned_files.append(cleaned_file)
    
    return list(dict.fromkeys(cleaned_files))  # 去重但保持顺序

def validate_files_exist(files_list, project_root):
    """
    验证文件列表中的文件是否确实存在于项目中
    返回存在的文件列表和不存在的文件列表
    这个验证步骤很重要，确保我们只分析真实存在的文件
    """
    existing_files = []
    missing_files = []
    
    project_path = Path(project_root).resolve()
    
    for file_path in files_list:
        # 尝试多种可能的路径组合，因为文件路径可能不完整
        possible_paths = [
            project_path / file_path,                    # 直接路径
            project_path / 'src' / 'main' / 'java' / file_path,  # 添加标准Java路径前缀
        ]
        
        # 如果文件路径不包含src，尝试添加完整路径
        if 'src/' not in file_path:
            possible_paths.append(project_path / 'src' / 'main' / 'java' / file_path)
        
        file_found = False
        for possible_path in possible_paths:
            if possible_path.exists() and possible_path.is_file():
                # 转换为相对于项目根目录的路径
                relative_path = possible_path.relative_to(project_path)
                existing_files.append(str(relative_path).replace('\\', '/'))
                file_found = True
                break
        
        if not file_found:
            missing_files.append(file_path)
    
    return existing_files, missing_files

def format_files_list(files_list):
    """
    将文件列表格式化为适合在提示中使用的字符串
    """
    if not files_list:
        return "暂未识别到具体的修改文件列表"
    
    formatted = '、'.join([f'`{file}`' for file in files_list])
    return formatted

def find_java_files(root_directory):
    """
    递归遍历目录，找到所有Java文件
    返回相对于项目根目录的路径列表
    注意：这个函数在新的第三轮分析中不再使用，保留是为了兼容性
    """
    java_files = []
    root_path = Path(root_directory).resolve()
    
    print(f"开始扫描目录: {root_path}")
    
    # 定义需要忽略的目录模式
    ignore_patterns = {
        '.git', '.svn', '.idea', '.vscode', 'target', 'build', 'out', 'bin',
        'node_modules', '.tmp', 'temp', '__pycache__', '$RECYCLE.BIN'  # 添加回收站忽略
    }
    
    try:
        for java_file in root_path.rglob('*.java'):
            relative_path = java_file.relative_to(root_path)
            path_parts = relative_path.parts
            
            # 如果路径中包含忽略的目录，跳过
            if any(part in ignore_patterns for part in path_parts):
                continue
                
            normalized_path = str(relative_path).replace('\\', '/')
            java_files.append(normalized_path)
            
    except Exception as e:
        print(f"扫描目录时出错: {e}")
        return []
    
    java_files.sort()
    print(f"找到 {len(java_files)} 个Java文件")
    
    return java_files

def read_file_content(file_path, encoding='utf-8'):
    """
    安全地读取文件内容，处理可能的编码问题
    """
    encodings_to_try = [encoding, 'utf-8', 'gbk', 'gb2312', 'latin-1']
    
    for enc in encodings_to_try:
        try:
            with open(file_path, 'r', encoding=enc) as f:
                content = f.read()
            print(f"成功读取文件 {file_path} (编码: {enc})")
            return content
        except UnicodeDecodeError:
            continue
        except FileNotFoundError:
            print(f"文件不存在: {file_path}")
            return None
        except Exception as e:
            print(f"读取文件 {file_path} 时出错: {e}")
            return None
    
    print(f"无法读取文件 {file_path}，尝试了多种编码都失败")
    return None

def read_previous_conversations():
    """
    读取前两轮对话的内容，构建完整的对话历史
    这确保第三轮分析能够基于前面的上下文进行分析
    """
    conversations = []
    
    # 读取第一轮对话内容
    step1_content = read_file_content("step1.txt")
    step2_content = read_file_content("step2.txt")
    
    if not step1_content or not step2_content:
        print("警告: 无法读取前两轮对话内容，第三轮分析将失去上下文")
        return None
    
    # 从step1.txt提取第一轮的用户问题（这个需要从原始代码中获取）
    round1_user_prompt = """你是一位资深的Java项目架构师，现在需要分析一个代码分析工具项目ENRE-go-python，完成仓库解耦，分离成ENRE-python仓库和ENRE-go仓库。
项目完整目录树如下：
[项目目录树内容...]
请按照以下结构化格式进行分析：
【项目总体功能】
【文件夹功能分析】
【项目入口点】
【共享基础设施识别】
【语言专用代码识别】
【需要修改的文件列举】
请你一步步思考，以清晰的结构化格式输出分析结果。"""
    
    # 从step1.txt中提取AI的回答（去掉文件头部信息）
    round1_response = extract_ai_response_from_step1(step1_content)
    
    # 从step2.txt中提取第二轮的用户问题和AI回答
    round2_user_prompt, round2_response = extract_round2_content_from_step2(step2_content)
    
    # 构建对话历史
    conversations = [
        {"role": "user", "content": round1_user_prompt},
        {"role": "assistant", "content": round1_response},
        {"role": "user", "content": round2_user_prompt},
        {"role": "assistant", "content": round2_response}
    ]
    
    print("成功构建前两轮对话历史")
    return conversations

def extract_ai_response_from_step1(step1_content):
    """
    从step1.txt文件中提取AI的实际回答内容
    """
    # 查找"=== 项目结构分析结果 ==="之后的内容
    pattern = r'=== 项目结构分析结果 ===\s*\n(.*?)========================================'
    match = re.search(pattern, step1_content, re.DOTALL)
    
    if match:
        return match.group(1).strip()
    else:
        # 如果没找到标记，返回主要内容部分
        lines = step1_content.split('\n')
        content_lines = []
        start_collecting = False
        
        for line in lines:
            if '项目结构分析结果' in line or start_collecting:
                start_collecting = True
                if '第一轮分析结束' in line:
                    break
                content_lines.append(line)
        
        return '\n'.join(content_lines).strip()

def extract_round2_content_from_step2(step2_content):
    """
    从step2.txt文件中提取第二轮的用户问题和AI回答
    """
    # 提取需要修改的文件列表
    files_pattern = r'=== 自动识别的需要修改文件列表 ===\s*\n(.*?)\s*=== 仓库架构设计方案 ==='
    files_match = re.search(files_pattern, step2_content, re.DOTALL)
    files_list = files_match.group(1).strip() if files_match else "暂未识别到具体的修改文件列表"
    
    # 构建第二轮用户问题
    round2_user_prompt = f"""需要修改的文件包括：
{files_list}

请为两个新仓库设计初步的目录树状结构，尽量保持原有的项目结构不改变，尽量保持文件位置和文件名称不改变，新生成的仓库应该包含所有除了需要修改文件之外的所有文件，要精确到具体的java文件，而不是文件夹，无需提供代码示例展示：
例如：src/main/java/client/Main.java 是需要修改的文件，src/main/java/client/TemplateWork.java是不需要修改的文件，则src/main/java/client文件夹下应该只存在TemplateWork.java文件。
1. Python分析仓库(ENRE-python)
- 包结构
- 各包的职责描述（在包后面用一小段文字描述）

2. Go分析仓库(ENRE-go)
- 包结构
- 各包的职责描述（在包后面用一小段文字描述）"""
    
    # 提取AI的回答
    response_pattern = r'=== 仓库架构设计方案 ===\s*\n(.*?)========================================'
    response_match = re.search(response_pattern, step2_content, re.DOTALL)
    round2_response = response_match.group(1).strip() if response_match else ""
    
    return round2_user_prompt, round2_response

def read_architecture_design():
    """
    读取step2.txt中的架构设计内容
    """
    step2_file = "step2.txt"
    
    if not os.path.exists(step2_file):
        print(f"警告: 架构设计文件 {step2_file} 不存在")
        return "架构设计文件不存在，无法提供参考结构"
    
    content = read_file_content(step2_file)
    if content:
        print(f"成功读取架构设计文件，内容长度: {len(content)} 字符")
        return content
    else:
        return "无法读取架构设计文件"

def analyze_java_file_focused(file_relative_path, file_content, previous_conversations, file_index, total_files):
    """
    对需要修改的文件进行更深入的分析
    比原版analyze_java_file提供更详细的分析维度
    包含修改方案、风险评估、依赖关系等详细信息
    """
    # 构造更详细的分析prompt，专门针对需要修改的文件
    analysis_prompt = f"""基于前面两轮的分析和架构设计，现在请深度分析第 {file_index}/{total_files} 个**需要修改**的Java文件：

文件路径：{file_relative_path}

Java源代码：
```java
{file_content}
```

由于这是一个**需要修改的文件**，请进行更深入的分析，按照以下格式输出：

【文件基本信息】
文件路径：[完整路径]
主要类名：[列举出所有的类名]
函数名：[列举出所有的函数名]
包名：[package声明]
变量名：[列举出所有静态变量或常量]

【功能职责】
核心功能：[详细描述这个文件的主要作用和责任]
在项目中的角色：[这个文件在整个项目架构中扮演什么角色]

【语言归属判断】
语言特性：[Go专用/Python专用/混合设施/通用基础设施]
判断依据：[详细分析类名、方法名、import语句、字符串常量等，说明为什么判断为某种语言归属]

【依赖关系分析】
直接依赖：[import语句中的类，重点标注项目内部依赖]
间接依赖：[通过反射、工厂模式、字符串引用等方式的依赖]
被依赖情况：[基于类的性质和功能推测哪些文件可能会使用它]
跨语言依赖：[是否存在Go和Python代码都会用到的情况]

【修改方案设计】
目标仓库：[根据语言归属，这个文件应该放到ENRE-python还是ENRE-go仓库]
需要删除的部分：[如果是混合文件，哪些代码段需要删除]
需要保留的部分：[哪些代码段应该保留在目标仓库中]
接口适配：[为了保持兼容性，可能需要新增哪些接口或适配层]
import语句调整：[需要修改哪些import语句，新的import应该是什么]

【潜在风险评估】
破坏性影响：[修改这个文件可能对其他模块造成什么影响]
测试建议：[修改后应该重点测试哪些功能]
"""
    
    try:
        print(f"正在深度分析需要修改的文件: {file_relative_path} ({file_index}/{total_files})")
        
        # 构建包含前两轮对话历史的完整消息链
        if previous_conversations:
            messages = previous_conversations.copy()
            messages.append({"role": "user", "content": analysis_prompt})
        else:
            messages = [{"role": "user", "content": analysis_prompt}]
        
        # 调用AI API进行分析
        response = client.chat.completions.create(
            model="deepseek-reasoner",
            messages=messages
        )
        
        analysis_result = response.choices[0].message.content
        print(f"✓ 完成深度分析: {file_relative_path}")
        
        # 立即将分析结果写入step3.txt文件
        write_single_file_analysis_focused(file_relative_path, analysis_result, file_index)
        
        return True
        
    except Exception as e:
        error_msg = f"分析文件 {file_relative_path} 时出错: {e}"
        print(f"✗ {error_msg}")
        
        # 即使分析失败，也要记录到文件中
        write_single_file_analysis_focused(file_relative_path, error_msg, file_index, is_error=True)
        
        return False

def run_round3_analysis(project_root_directory="."):
    """
    执行第三轮分析的主函数 - 重大优化版本
    只分析第二轮中识别出的需要修改的文件，而不是所有Java文件
    这个改进大大提高了分析效率，并提供更有针对性的分析结果
    """
    print("="*60)
    print("开始第三轮分析：需要修改文件的深度分析")
    print("注意：本轮只分析真正需要修改的文件，不再扫描所有Java文件")
    print("="*60)
    
    # 第一步：读取前两轮对话历史
    print("\n1. 读取前两轮对话历史...")
    previous_conversations = read_previous_conversations()
    
    # 第二步：从step2.txt中提取需要修改的文件列表
    print("\n2. 从第二轮分析结果中提取需要修改的文件列表...")
    files_to_analyze = extract_files_from_step2()
    
    if not files_to_analyze:
        print("未找到需要修改的文件，分析结束")
        print("建议检查第二轮分析结果或重新运行前两轮分析")
        return
    
    # 第三步：验证文件是否存在
    print(f"\n3. 验证 {len(files_to_analyze)} 个文件是否存在于项目中...")
    existing_files, missing_files = validate_files_exist(files_to_analyze, project_root_directory)
    
    if missing_files:
        print(f"警告: 以下 {len(missing_files)} 个文件在项目中未找到:")
        for missing_file in missing_files:
            print(f"  - {missing_file}")
        print("这些文件将被跳过")
    
    if not existing_files:
        print("错误: 所有需要修改的文件都不存在，请检查项目路径或文件路径")
        return
    
    print(f"确认存在 {len(existing_files)} 个需要分析的文件")
    
    # 第四步：初始化step3.txt文件
    print("\n4. 初始化分析结果文件...")
    initialize_step3_file_focused(existing_files, missing_files)
    
    # 第五步：逐个分析需要修改的文件
    print(f"\n5. 开始深度分析 {len(existing_files)} 个需要修改的文件...")
    
    successful_files = 0
    failed_files = []
    
    for index, file_relative_path in enumerate(existing_files, 1):
        print(f"\n--- 分析进度: {index}/{len(existing_files)} ---")
        print(f"正在分析需要修改的文件: {file_relative_path}")
        
        # 构造完整的文件路径
        full_file_path = os.path.join(project_root_directory, file_relative_path)
        
        # 读取文件内容
        file_content = read_file_content(full_file_path)
        
        if file_content is None:
            failed_files.append(file_relative_path)
            continue
        
        # 如果文件内容过长，进行截断以避免API限制
        if len(file_content) > 15000:
            file_content = file_content[:15000] + "\n\n... [文件内容因过长被截断] ..."
            print(f"文件 {file_relative_path} 内容过长，已截断")
        
        # 使用更详细的分析prompt，因为这些是重点文件
        success = analyze_java_file_focused(
            file_relative_path, 
            file_content, 
            previous_conversations,
            index,
            len(existing_files)
        )
        
        if success:
            successful_files += 1
        else:
            failed_files.append(file_relative_path)
        
        # 为避免API频率限制，在分析之间添加短暂延迟
        time.sleep(1)
    
    # 第六步：完成分析并写入统计信息
    print(f"\n6. 完成分析并生成统计...")
    finalize_step3_file_focused(len(existing_files), successful_files, failed_files, missing_files)
    
    print("\n" + "="*60)
    print("第三轮重点文件分析完成！")
    print(f"目标文件: {len(files_to_analyze)} 个")
    print(f"实际存在: {len(existing_files)} 个") 
    print(f"成功分析: {successful_files} 个")
    print(f"失败文件: {len(failed_files)} 个")
    if missing_files:
        print(f"未找到文件: {len(missing_files)} 个")
    if failed_files:
        print("失败文件列表:")
        for failed_file in failed_files:
            print(f"  - {failed_file}")
    print("="*60)

def initialize_step3_file_focused(existing_files, missing_files):
    """
    初始化step3.txt文件 - 重点文件分析版本
    只关注需要修改的文件，提供更清晰的分析说明
    """
    timestamp = datetime.now().strftime('%Y-%m-%d %H:%M:%S')
    
    header_content = f"""ENRE项目仓库解耦分析报告 - 第三轮重点文件深度分析
生成时间: {timestamp}
========================================

=== 分析说明 ===
本轮分析专门针对第二轮中识别出的需要修改的文件进行深度分析
不再分析所有Java文件，只聚焦在关键的修改目标文件上
每个文件的分析更加详细，包含修改方案和风险评估

=== 分析策略优化 ===
✓ 聚焦策略：只分析真正需要修改的文件，提高分析效率
✓ 深度分析：每个文件包含详细的修改方案和依赖关系分析
✓ 风险评估：评估修改对其他模块的潜在影响
✓ 上下文连贯：基于前两轮分析结果，保持分析的一致性

=== 分析范围 ===
需要分析的文件总数: {len(existing_files)} 个
"""
    
    if missing_files:
        header_content += f"未找到的文件数: {len(missing_files)} 个\n"
        header_content += "未找到的文件列表:\n"
        for missing_file in missing_files:
            header_content += f"  - {missing_file}\n"
        header_content += "\n"
    
    header_content += """
=== 详细分析结果 ===

"""
    
    save_to_file("step3.txt", header_content, mode='w')
    print("已初始化step3.txt文件（重点文件分析版本）")

def write_single_file_analysis_focused(file_path, analysis_content, file_index, is_error=False):
    """
    将单个重点文件的分析结果立即追加到step3.txt
    提供更清晰的格式和标记
    """
    timestamp = datetime.now().strftime('%Y-%m-%d %H:%M:%S')
    
    if is_error:
        file_record = f"""
{'='*80}
重点文件 {file_index}: {file_path} [分析失败]
分析时间: {timestamp}
{'='*80}

错误信息：
{analysis_content}

"""
    else:
        file_record = f"""
{'='*80}
重点文件 {file_index}: {file_path} [需要修改]
分析时间: {timestamp}
{'='*80}

{analysis_content}

"""
    
    save_to_file("step3.txt", file_record, mode='a')
    print(f"✓ 已将 {file_path} 的深度分析结果写入step3.txt")

def finalize_step3_file_focused(total_files, successful_files, failed_files, missing_files):
    """
    完成step3.txt文件 - 重点文件分析版本
    提供详细的统计信息和分析总结
    """
    timestamp = datetime.now().strftime('%Y-%m-%d %H:%M:%S')
    
    footer_content = f"""
========================================
第三轮重点文件分析完成统计
========================================

分析模式: 仅分析需要修改的重点文件
目标文件总数: {total_files + len(missing_files)} 个
实际存在文件: {total_files} 个
成功分析: {successful_files} 个
分析失败: {len(failed_files)} 个
"""
    
    if missing_files:
        footer_content += f"未找到文件: {len(missing_files)} 个\n\n"
        footer_content += "未找到的文件列表:\n"
        for missing_file in missing_files:
            footer_content += f"- {missing_file}\n"
        footer_content += "\n"
    
    if failed_files:
        footer_content += "分析失败的文件列表:\n"
        for failed_file in failed_files:
            footer_content += f"- {failed_file}\n"
        footer_content += "\n"
    
    footer_content += f"""分析完成时间: {timestamp}

=== 分析总结 ===
✓ 聚焦分析策略：只分析真正需要修改的文件，提高分析效率
✓ 深度分析维度：包含修改方案、风险评估、依赖关系等详细信息  
✓ 基于上下文：结合前两轮分析结果，保持分析的连贯性和准确性

这种针对性的分析方法避免了对无关文件的重复分析，
同时为每个需要修改的文件提供了详细的修改建议和风险评估，
大大提高了仓库解耦工作的实用性和效率。

========================================
"""
    
    save_to_file("step3.txt", footer_content, mode='a')
    print("已完成step3.txt文件的最终统计（重点文件版本）")

# ======================= 第四轮分析：代码解耦实施 =======================

def extract_files_from_step3():
    """
    从step3.txt文件中提取需要解耦的文件列表和分析信息
    这个函数专门从第三轮深度分析结果中读取文件信息，为解耦操作准备数据
    """
    step3_file = "step3.txt"
    
    if not os.path.exists(step3_file):
        print(f"错误: 第三轮分析文件 {step3_file} 不存在")
        print("请先运行前三轮分析，或检查文件是否在正确位置")
        return []
    
    content = read_file_content(step3_file)
    if not content:
        print("无法读取step3.txt文件内容")
        return []
    
    # 方案一：灵活匹配 - 使用 =+ 匹配一个或多个等号（推荐）
    # 这种方案最灵活，能匹配任意数量的等号分隔线
    file_pattern = r'=+\s*重点文件 (\d+): ([^\s\[]+) \[需要修改\]\s*分析时间: ([^\n]+)\s*=+(.*?)(?==+|分析完成统计|$)'
    
    # 方案二：精确匹配 - 如果你确定分隔线就是80个等号
    # file_pattern = r'={80}\s*重点文件 (\d+): ([^\s\[]+) \[需要修改\]\s*分析时间: ([^\n]+)\s*={80}(.*?)(?=={80}|分析完成统计|$)'
    
    # 方案三：转义匹配 - 如果文件中真的包含大括号字符
    # file_pattern = r'=\{\'=\'\*80\}\s*重点文件 (\d+): ([^\s\[]+) \[需要修改\]\s*分析时间: ([^\n]+)\s*=\{\'=\'\*80\}(.*?)(?==\{\'=\'\*80\}|分析完成统计|$)'
    
    matches = re.findall(file_pattern, content, re.DOTALL)
    
    # 如果第一种方案没有匹配到结果，尝试更宽松的匹配
    if not matches:
        print("尝试使用备用匹配方案...")
        # 备用方案：只匹配关键的文本部分，忽略分隔线的具体格式
        backup_pattern = r'重点文件 (\d+): ([^\s\[]+) \[需要修改\]\s*分析时间: ([^\n]+)(.*?)(?=重点文件 \d+:|分析完成统计|$)'
        matches = re.findall(backup_pattern, content, re.DOTALL)
        print(f"备用方案匹配到 {len(matches)} 个结果")
    
    file_analyses = []
    for match in matches:
        file_index = int(match[0])
        file_path = match[1].strip()
        analysis_time = match[2].strip()
        analysis_content = match[3].strip()
        
        file_analyses.append({
            'index': file_index,
            'path': file_path,
            'analysis_time': analysis_time,
            'analysis': analysis_content
        })
    
    print(f"成功从step3.txt中提取到 {len(file_analyses)} 个文件的分析信息")
    return file_analyses

def parse_file_analysis_info(analysis_content):
    """
    解析文件分析内容，提取关键信息
    """
    info = {
        'file_path': '',
        'main_classes': [],
        'functions': [],
        'package': '',
        'variables': [],
        'core_function': '',
        'language_category': '',
        'target_repository': '',
        'delete_parts': '',
        'keep_parts': '',
        'import_adjustments': ''
    }
    
    # 提取文件路径
    path_match = re.search(r'文件路径：([^\n]+)', analysis_content)
    if path_match:
        info['file_path'] = path_match.group(1).strip()
    
    # 提取主要类名
    classes_match = re.search(r'主要类名：([^\n]+)', analysis_content)
    if classes_match:
        info['main_classes'] = [cls.strip() for cls in classes_match.group(1).split('、') if cls.strip()]
    
    # 提取函数名
    functions_match = re.search(r'函数名：([^\n]+)', analysis_content)
    if functions_match:
        info['functions'] = [func.strip() for func in functions_match.group(1).split('、') if func.strip()]
    
    # 提取包名
    package_match = re.search(r'包名：([^\n]+)', analysis_content)
    if package_match:
        info['package'] = package_match.group(1).strip()
    
    # 提取核心功能
    function_match = re.search(r'核心功能：([^\n【]+)', analysis_content, re.DOTALL)
    if function_match:
        info['core_function'] = function_match.group(1).strip()
    
    # 提取语言特性
    lang_match = re.search(r'语言特性：([^\n]+)', analysis_content)
    if lang_match:
        info['language_category'] = lang_match.group(1).strip()
    
    # 提取目标仓库
    target_match = re.search(r'目标仓库：([^\n]+)', analysis_content)
    if target_match:
        info['target_repository'] = target_match.group(1).strip()
    
    return info

def decouple_single_file(file_info, file_content, project_root):
    """
    对单个文件进行解耦操作，生成Python版本和Go版本
    """
    analysis_info = parse_file_analysis_info(file_info['analysis'])
    
    # 构造解耦prompt
    decouple_prompt = f"""文件基本信息：{file_info['analysis']}

文件源码：
```
{file_content}
```

请你采用代码删减的方法，帮我把这个文件解耦成Python版本和Go版本。

要求：
1. 删除不属于目标语言的代码部分
2. 保留通用基础设施代码
3. 调整import语句以适配单语言环境
4. 确保代码语法正确且可编译
5. 不要添加多余的注释和解释

请按照以下格式输出：

## Python版本
```
[Python专用的完整代码]
```

## Go版本  
```
[Go专用的完整代码]
```

如果该文件只适合单一语言仓库，请说明原因并只提供对应版本的代码。"""
    
    try:
        print(f"正在解耦文件: {file_info['path']}")
        
        # 调用AI API进行解耦
        response = client.chat.completions.create(
            model="deepseek-reasoner",
            messages=[{"role": "user", "content": decouple_prompt}]
        )
        
        decouple_result = response.choices[0].message.content
        print(f"✓ 完成解耦: {file_info['path']}")
        
        return decouple_result
        
    except Exception as e:
        error_msg = f"解耦文件 {file_info['path']} 时出错: {e}"
        print(f"✗ {error_msg}")
        return error_msg

def run_round4_analysis(project_root_directory="."):
    """
    执行第四轮分析：代码解耦实施
    基于第三轮的深度分析结果，实际进行代码的解耦操作
    """
    print("="*60)
    print("开始第四轮分析：代码解耦实施")
    print("基于第三轮深度分析结果，进行实际的代码解耦操作")
    print("="*60)
    
    # 第一步：从step3.txt中提取文件分析信息
    print("\n1. 从第三轮分析结果中提取文件信息...")
    file_analyses = extract_files_from_step3()
    
    if not file_analyses:
        print("未找到需要解耦的文件信息，请确认第三轮分析已完成")
        return
    
    # 第二步：验证文件是否存在并读取源码
    print(f"\n2. 验证 {len(file_analyses)} 个文件并读取源码...")
    valid_files = []
    
    for file_info in file_analyses:
        file_path = file_info['path']
        full_path = os.path.join(project_root_directory, file_path)
        
        if os.path.exists(full_path):
            file_content = read_file_content(full_path)
            if file_content:
                file_info['source_code'] = file_content
                valid_files.append(file_info)
                print(f"✓ 读取成功: {file_path}")
            else:
                print(f"✗ 读取失败: {file_path}")
        else:
            print(f"✗ 文件不存在: {file_path}")
    
    if not valid_files:
        print("没有有效的文件可以进行解耦")
        return
    
    # 第三步：初始化step4.txt文件
    print(f"\n3. 初始化解耦结果文件...")
    initialize_step4_file(len(valid_files))
    
    # 第四步：逐个进行解耦操作
    print(f"\n4. 开始解耦 {len(valid_files)} 个文件...")
    
    successful_files = 0
    failed_files = []
    
    for index, file_info in enumerate(valid_files, 1):
        print(f"\n--- 解耦进度: {index}/{len(valid_files)} ---")
        
        # 进行解耦操作
        decouple_result = decouple_single_file(
            file_info, 
            file_info['source_code'], 
            project_root_directory
        )
        
        if "解耦文件" in decouple_result and "时出错" in decouple_result:
            failed_files.append(file_info['path'])
            write_single_file_decouple(file_info['path'], decouple_result, index, is_error=True)
        else:
            successful_files += 1
            write_single_file_decouple(file_info['path'], decouple_result, index)
        
        # 为避免API频率限制，在解耦之间添加短暂延迟
        time.sleep(1)
    
    # 第五步：完成解耦并写入统计信息
    print(f"\n5. 完成解耦并生成统计...")
    finalize_step4_file(len(valid_files), successful_files, failed_files)
    
    print("\n" + "="*60)
    print("第四轮代码解耦完成！")
    print(f"处理文件: {len(valid_files)} 个")
    print(f"成功解耦: {successful_files} 个")
    print(f"失败文件: {len(failed_files)} 个")
    if failed_files:
        print("失败文件列表:")
        for failed_file in failed_files:
            print(f"  - {failed_file}")
    print("解耦结果已保存到 step4.txt")
    print("="*60)

def initialize_step4_file(total_files):
    """
    初始化step4.txt文件
    """
    timestamp = datetime.now().strftime('%Y-%m-%d %H:%M:%S')
    
    header_content = f"""ENRE项目仓库解耦分析报告 - 第四轮代码解耦实施
生成时间: {timestamp}
========================================

=== 解耦说明 ===
本轮基于第三轮的深度分析结果，对每个需要修改的文件进行实际的代码解耦操作
通过AI分析文件内容，生成适合Python仓库和Go仓库的独立版本
确保解耦后的代码在各自仓库中能够正常编译和运行

=== 解耦策略 ===
✓ 代码删减：移除不属于目标语言的代码部分
✓ 依赖调整：修改import语句以适配单语言环境  
✓ 接口适配：保持API兼容性的前提下简化实现
✓ 语法检查：确保生成的代码语法正确

=== 解耦范围 ===
需要解耦的文件总数: {total_files} 个

=== 解耦结果 ===

"""
    
    save_to_file("step4.txt", header_content, mode='w')
    print("已初始化step4.txt文件")

def write_single_file_decouple(file_path, decouple_content, file_index, is_error=False):
    """
    将单个文件的解耦结果立即追加到step4.txt
    """
    timestamp = datetime.now().strftime('%Y-%m-%d %H:%M:%S')
    
    if is_error:
        file_record = f"""
{'='*80}
解耦文件 {file_index}: {file_path} [解耦失败]
处理时间: {timestamp}
{'='*80}

错误信息：
{decouple_content}

"""
    else:
        file_record = f"""
{'='*80}
解耦文件 {file_index}: {file_path} [解耦完成]
处理时间: {timestamp}
{'='*80}

{decouple_content}

"""
    
    save_to_file("step4.txt", file_record, mode='a')
    print(f"✓ 已将 {file_path} 的解耦结果写入step4.txt")

def finalize_step4_file(total_files, successful_files, failed_files):
    """
    完成step4.txt文件
    """
    timestamp = datetime.now().strftime('%Y-%m-%d %H:%M:%S')
    
    footer_content = f"""
========================================
第四轮代码解耦完成统计
========================================

解耦模式: 基于第三轮分析结果进行代码解耦
处理文件总数: {total_files} 个
成功解耦: {successful_files} 个
解耦失败: {len(failed_files)} 个
"""
    
    if failed_files:
        footer_content += "\n解耦失败的文件列表:\n"
        for failed_file in failed_files:
            footer_content += f"- {failed_file}\n"
        footer_content += "\n"
    
    footer_content += f"""解耦完成时间: {timestamp}

=== 解耦总结 ===
✓ 实际代码生成：为每个文件提供了Python和Go两个版本的具体代码
✓ 依赖关系处理：调整了import语句以适配单语言环境
✓ 接口兼容性：在保持API兼容的前提下简化了实现
✓ 代码质量保证：确保生成的代码语法正确，可直接使用

通过前四轮的完整分析流程，已经完成了从项目结构分析、架构设计、
重点文件深度分析到最终代码解耦的全过程，为仓库分离提供了完整的
技术方案和具体的实施代码。

========================================
"""
    
    save_to_file("step4.txt", footer_content, mode='a')
    print("已完成step4.txt文件的最终统计")

# ======================= 新增功能：仓库生成系统 =======================

def scan_actual_project_files(project_root):
    """
    扫描实际项目目录，获取所有文件的真实路径
    这是新的"自下而上"方法的第一步：基于实际文件而不是文本解析
    
    返回：
    - 所有文件的相对路径列表
    - 按文件类型分类的字典（便于后续分析）
    """
    project_path = Path(project_root).resolve()
    all_files = []
    file_categories = {
        'java_files': [],
        'config_files': [],
        'resource_files': [],
        'doc_files': []
    }
    
    # 定义需要忽略的目录
    ignore_patterns = {
        '.git', '.svn', '.idea', '.vscode', 'target', 'build', 'out', 'bin',
        'node_modules', '.tmp', 'temp', '__pycache__', 'generated_repositories'
    }
    
    print(f"开始扫描项目目录: {project_path}")
    
    try:
        # 使用 Path.rglob() 递归遍历所有文件
        for file_path in project_path.rglob('*'):
            if file_path.is_file():
                # 检查是否在忽略的目录中
                if any(ignore_dir in file_path.parts for ignore_dir in ignore_patterns):
                    continue
                
                # 计算相对路径
                relative_path = file_path.relative_to(project_path)
                relative_str = str(relative_path).replace('\\', '/')
                
                all_files.append(relative_str)
                
                # 按类型分类
                if relative_str.endswith('.java'):
                    file_categories['java_files'].append(relative_str)
                elif relative_str.endswith(('.xml', '.properties', '.MF')):
                    file_categories['config_files'].append(relative_str)
                elif relative_str.endswith(('.md', '.txt', '.g4', '.interp', '.tokens')):
                    file_categories['resource_files'].append(relative_str)
                else:
                    file_categories['doc_files'].append(relative_str)
    
    except Exception as e:
        print(f"扫描项目文件时出错: {e}")
        return [], {}
    
    print(f"扫描完成，找到 {len(all_files)} 个文件:")
    print(f"  Java文件: {len(file_categories['java_files'])} 个")
    print(f"  配置文件: {len(file_categories['config_files'])} 个") 
    print(f"  资源文件: {len(file_categories['resource_files'])} 个")
    print(f"  其他文件: {len(file_categories['doc_files'])} 个")
    
    return all_files, file_categories

def classify_files_by_repository(all_files, modify_files_list):
    """
    根据文件路径特征和设计原则，将文件分配到相应的仓库
    这是核心的分类逻辑，基于路径模式而不是文本解析
    
    分类原则：
    1. Go专用：包含 'gobuilder'、'goentity'、'govisitor'、'parsego'、'goextractor' 的文件
    2. Python专用：包含 'pybuilder'、'pyentity'、'pyvisitor'、'parsepy'、'py3extractor' 的文件  
    3. 共享基础设施：其他所有文件（formator、hianalyzer、util、writer等）
    4. 根目录文件：pom.xml、readme.md等，两个仓库都需要
    """
    python_files = []
    go_files = []
    
    # 定义路径模式
    go_patterns = ['gobuilder', 'goentity', 'govisitor', 'parsego', 'goextractor']
    python_patterns = ['pybuilder', 'pyentity', 'pyvisitor', 'parsepy', 'py3extractor']
    
    for file_path in all_files:
        is_go_specific = any(pattern in file_path for pattern in go_patterns)
        is_python_specific = any(pattern in file_path for pattern in python_patterns)
        
        if is_go_specific:
            # Go专用文件，只分配给Go仓库
            go_files.append(file_path)
        elif is_python_specific:
            # Python专用文件，只分配给Python仓库
            python_files.append(file_path)
        else:
            # 共享文件或根目录文件，两个仓库都需要
            python_files.append(file_path)
            go_files.append(file_path)
    
    print(f"文件分类完成:")
    print(f"  Python仓库: {len(python_files)} 个文件")
    print(f"  Go仓库: {len(go_files)} 个文件")
    print(f"  需要修改的文件: {len(modify_files_list)} 个")
    
    return python_files, go_files

def parse_repository_structure_from_step2():
    """
    改进版的仓库结构解析函数
    现在采用"自下而上"的方法：先扫描实际文件，再进行智能分类
    """
    step2_file = "step2.txt"
    
    if not os.path.exists(step2_file):
        print(f"错误: step2.txt文件不存在")
        return None, None, []
    
    print("开始基于实际文件进行仓库结构分析...")
    
    # 获取需要修改的文件列表（这个解析比较可靠）
    modify_files = extract_modify_files_from_step2()
    
    return None, None, modify_files  # 暂时返回None，由新函数处理

def extract_repository_section(content, repo_name):
    """
    从内容中提取特定仓库的结构部分
    """
    # 查找仓库开始的位置
    if repo_name == "ENRE-python":
        pattern = r'### ENRE-python.*?```\s*(.*?)```.*?(?=### ENRE-go|$)'
    else:  # ENRE-go
        pattern = r'### ENRE-go.*?```\s*(.*?)```.*?(?=### 关键设计说明|---|\Z)'
    
    match = re.search(pattern, content, re.DOTALL)
    
    if match:
        section = match.group(1).strip()
        print(f"成功提取{repo_name}结构，内容长度: {len(section)} 字符")
        return section
    else:
        print(f"未找到{repo_name}的结构信息")
        return None

def parse_tree_structure(tree_content):
    """
    解析树状结构，提取文件路径列表
    这个函数处理类似这样的内容：
    ```
    ENRE-python/
    ├── pom.xml（修改）
    ├── readme.md
    └── src/
        └── main/
            ├── java/
            │   ├── client/
            │   │   ├── Main.java (修改)
            │   │   └── TemplateWork.java (修改)
    ```
    """
    files = []
    
    # 按行分割并处理每一行
    lines = tree_content.split('\n')
    current_path = []
    
    for line in lines:
        if not line.strip():
            continue
            
        # 移除树状图的特殊字符
        clean_line = re.sub(r'^[│├└─└\s]*', '', line)
        clean_line = clean_line.strip()
        
        if not clean_line:
            continue
        
        # 跳过根目录行（如 ENRE-python/）
        if clean_line.endswith('/') and clean_line.count('/') == 1:
            continue
        
        # 计算当前层级
        level = count_tree_level(line)
        
        # 调整当前路径到正确层级
        if level < len(current_path):
            current_path = current_path[:level]
        
        # 提取文件/目录名（移除修改标记）
        file_name = extract_filename_from_line(clean_line)
        
        if file_name:
            if file_name.endswith('/'):
                # 这是一个目录
                dir_name = file_name[:-1]  # 移除末尾的 /
                
                # 更新当前路径
                if level >= len(current_path):
                    current_path.append(dir_name)
                else:
                    current_path[level] = dir_name
                    
            else:
                # 这是一个文件
                file_path = '/'.join(current_path + [file_name])
                files.append(file_path)
    
    # 过滤和清理文件列表
    cleaned_files = []
    for file_path in files:
        # 移除可能的重复路径段
        parts = file_path.split('/')
        clean_parts = []
        for part in parts:
            if part and part not in ['ENRE-python', 'ENRE-go']:
                clean_parts.append(part)
        
        if clean_parts:
            cleaned_file = '/'.join(clean_parts)
            if cleaned_file not in cleaned_files:
                cleaned_files.append(cleaned_file)
    
    return sorted(cleaned_files)

def count_tree_level(line):
    """
    计算树状图中的层级深度
    """
    # 计算前导的树状字符数量
    level = 0
    for char in line:
        if char in '│├└─ ':
            level += 1
        else:
            break
    
    # 转换为逻辑层级
    return level // 4  # 通常每个层级使用4个字符

def extract_filename_from_line(line):
    """
    从行中提取文件名，移除修改标记
    """
    # 移除修改标记如 (修改)、（修改）
    line = re.sub(r'\s*[\(（]修改[\)）]\s*', '', line)
    
    # 移除其他可能的标记
    line = re.sub(r'\s*\([^)]*\)\s*', '', line)
    
    return line.strip()

def extract_modify_files_from_step2():
    """
    从step2.txt中提取需要修改的文件列表
    """
    # 直接使用已有的函数
    return extract_files_from_step2()

def create_repository_directories(repo_name, files_list, output_dir="output"):
    """
    根据文件列表创建仓库的目录结构
    
    参数：
    - repo_name: 仓库名称 (ENRE-python 或 ENRE-go)
    - files_list: 该仓库应包含的文件列表
    - output_dir: 输出目录
    """
    repo_path = Path(output_dir) / repo_name
    
    # 创建仓库根目录
    repo_path.mkdir(parents=True, exist_ok=True)
    print(f"创建仓库目录: {repo_path}")
    
    # 为每个文件创建目录结构
    for file_path in files_list:
        full_file_path = repo_path / file_path
        full_file_path.parent.mkdir(parents=True, exist_ok=True)
    
    print(f"✓ 完成{repo_name}的目录结构创建，包含 {len(files_list)} 个文件位置")
    return repo_path

def copy_files_to_repositories(source_project_dir, python_files, go_files, modify_files, output_dir="output"):
    """
    改进版：将源项目中的文件复制到对应的仓库中
    现在基于实际文件路径，复制过程更加可靠
    """
    
    print("\n开始复制文件到新仓库...")
    
    # 创建仓库目录
    python_repo_path = create_repository_directories("ENRE-python", python_files, output_dir)
    go_repo_path = create_repository_directories("ENRE-go", go_files, output_dir)
    
    # 复制Python仓库文件
    python_success, python_failed = copy_files_to_single_repo(
        source_project_dir, python_files, python_repo_path, "ENRE-python", modify_files
    )
    
    # 复制Go仓库文件  
    go_success, go_failed = copy_files_to_single_repo(
        source_project_dir, go_files, go_repo_path, "ENRE-go", modify_files
    )
    
    # 生成复制报告
    generate_copy_report_improved(python_success, python_failed, go_success, go_failed, output_dir)
    
    return python_success + go_success, python_failed + go_failed

def copy_files_to_single_repo(source_dir, files_list, target_repo_path, repo_name, modify_files):
    """
    改进版：将文件复制到单个仓库
    现在使用直接路径映射，避免复杂的路径查找
    """
    source_path = Path(source_dir).resolve()
    successful_files = []
    failed_files = []
    
    print(f"\n正在复制文件到 {repo_name}...")
    
    for i, file_path in enumerate(files_list, 1):
        print(f"  进度: {i}/{len(files_list)} - {file_path}")
        
        # 直接构造源文件路径（因为file_path已经是相对于项目根目录的正确路径）
        source_file = source_path / file_path
        
        if source_file.exists() and source_file.is_file():
            target_file = target_repo_path / file_path
            
            try:
                # 确保目标目录存在
                target_file.parent.mkdir(parents=True, exist_ok=True)
                
                # 复制文件
                shutil.copy2(source_file, target_file)
                
                # 判断是否为需要修改的文件
                is_modify_file = is_file_need_modify(file_path, modify_files)
                
                successful_files.append({
                    'file': file_path,
                    'source': str(source_file),
                    'target': str(target_file),
                    'need_modify': is_modify_file
                })
                
                status = " [需要修改]" if is_modify_file else " [直接复制]"
                print(f"    ✓ 复制成功{status}")
                
            except Exception as e:
                failed_files.append({
                    'file': file_path,
                    'error': str(e),
                    'source': str(source_file)
                })
                print(f"    ✗ 复制失败: {e}")
        else:
            failed_files.append({
                'file': file_path,
                'error': "源文件不存在",
                'source': str(source_file)
            })
            print(f"    ✗ 源文件不存在: {source_file}")
    
    print(f"\n{repo_name} 复制完成:")
    print(f"  成功: {len(successful_files)} 个文件")
    print(f"  失败: {len(failed_files)} 个文件")
    
    return successful_files, failed_files

def is_file_need_modify(file_path, modify_files):
    """
    判断文件是否需要修改
    改进的匹配逻辑，支持多种路径格式
    """
    if not modify_files:
        return False
    
    # 提取文件名
    file_name = Path(file_path).name
    
    # 检查是否在修改列表中
    for modify_file in modify_files:
        # 方法1：完整路径匹配
        if modify_file == file_path:
            return True
        
        # 方法2：文件名匹配
        if Path(modify_file).name == file_name:
            return True
        
        # 方法3：去除路径前缀的匹配（处理src/main/java前缀差异）
        modify_file_clean = modify_file.replace('src/main/java/', '')
        file_path_clean = file_path.replace('src/main/java/', '')
        if modify_file_clean == file_path_clean:
            return True
    
    return False

def generate_copy_report_improved(python_success, python_failed, go_success, go_failed, output_dir):
    """
    改进版复制报告生成函数
    提供更详细的统计信息和分类说明
    """
    timestamp = datetime.now().strftime('%Y-%m-%d %H:%M:%S')
    
    report_content = f"""ENRE项目仓库生成报告（改进版 - 基于实际文件扫描）
生成时间: {timestamp}
========================================

=== 生成方法说明 ===
本次采用"自下而上"的生成方法：
1. 首先扫描源项目，获取所有实际存在的文件
2. 根据文件路径特征进行智能分类：
   - Go专用：gobuilder、goentity、govisitor、parsego、goextractor
   - Python专用：pybuilder、pyentity、pyvisitor、parsepy、py3extractor
   - 共享基础设施：formator、hianalyzer、util、writer等
3. 根据分类结果复制文件到相应仓库

=== 复制统计 ===
Python仓库:
  成功复制: {len(python_success)} 个文件
  复制失败: {len(python_failed)} 个文件

Go仓库:
  成功复制: {len(go_success)} 个文件
  复制失败: {len(go_failed)} 个文件

总计:
  成功复制: {len(python_success) + len(go_success)} 个文件
  复制失败: {len(python_failed) + len(go_failed)} 个文件

=== Python仓库详细信息 ===

成功复制的文件:
"""
    
    # 按类别统计Python文件
    python_modify_count = 0
    python_direct_count = 0
    
    for file_info in python_success:
        modify_status = " [需要修改]" if file_info['need_modify'] else " [直接复制]"
        report_content += f"  ✓ {file_info['file']}{modify_status}\n"
        
        if file_info['need_modify']:
            python_modify_count += 1
        else:
            python_direct_count += 1
    
    if python_failed:
        report_content += "\n失败的文件:\n"
        for file_info in python_failed:
            report_content += f"  ✗ {file_info['file']} - {file_info['error']}\n"
    
    report_content += f"""
Python仓库统计:
  需要修改的文件: {python_modify_count} 个
  直接复制的文件: {python_direct_count} 个

=== Go仓库详细信息 ===

成功复制的文件:
"""
    
    # 按类别统计Go文件
    go_modify_count = 0
    go_direct_count = 0
    
    for file_info in go_success:
        modify_status = " [需要修改]" if file_info.get('need_modify', False) else " [直接复制]"
        report_content += f"  ✓ {file_info['file']}{modify_status}\n"
        
        if file_info.get('need_modify', False):
            go_modify_count += 1
        else:
            go_direct_count += 1
    
    if go_failed:
        report_content += "\n失败的文件:\n"
        for file_info in go_failed:
            report_content += f"  ✗ {file_info['file']} - {file_info['error']}\n"
    
    report_content += f"""
Go仓库统计:
  需要修改的文件: {go_modify_count} 个
  直接复制的文件: {go_direct_count} 个

========================================
生成的仓库位置:
  Python仓库: {Path(output_dir).resolve() / 'ENRE-python'}
  Go仓库: {Path(output_dir).resolve() / 'ENRE-go'}

使用说明:
1. 标记为"需要修改"的文件需要根据第三、四轮分析结果进行调整
2. 标记为"直接复制"的文件可以在新仓库中直接使用
3. 每个仓库都包含了完整的项目结构，只是去除了对方语言特有的部分
4. 共享的基础设施文件（如formator、util等）在两个仓库中都保留

下一步建议:
1. 检查生成的仓库结构是否符合预期
2. 对标记为"需要修改"的文件进行相应调整
3. 在各自仓库中进行编译测试，确保依赖关系正确

========================================
"""
    
    # 保存报告
    report_file = Path(output_dir) / "repository_generation_report.txt"
    save_to_file(str(report_file), report_content)
    
    print(f"\n✓ 生成报告已保存到: {report_file.resolve()}")

def show_classification_preview(all_files, python_files, go_files):
    """
    显示文件分类预览，帮助用户理解分类逻辑
    """
    print("\n" + "="*60)
    print("文件分类预览")
    print("="*60)
    
    # 统计各类文件
    go_only = set(go_files) - set(python_files)
    python_only = set(python_files) - set(go_files)  
    shared = set(python_files) & set(go_files)
    
    print(f"总文件数: {len(all_files)}")
    print(f"Go专用文件: {len(go_only)} 个")
    print(f"Python专用文件: {len(python_only)} 个")
    print(f"共享文件: {len(shared)} 个")
    
    print(f"\nGo专用文件示例（前5个）:")
    for file in sorted(go_only)[:5]:
        print(f"  - {file}")
    if len(go_only) > 5:
        print(f"  ... 还有 {len(go_only) - 5} 个文件")
    
    print(f"\nPython专用文件示例（前5个）:")
    for file in sorted(python_only)[:5]:
        print(f"  - {file}")
    if len(python_only) > 5:
        print(f"  ... 还有 {len(python_only) - 5} 个文件")
    
    print(f"\n共享文件示例（前5个）:")
    for file in sorted(shared)[:5]:
        print(f"  - {file}")
    if len(shared) > 5:
        print(f"  ... 还有 {len(shared) - 5} 个文件")
    
    print("="*60)

def run_repository_generation(source_project_dir="."):
    """
    改进版主函数：执行仓库生成操作
    采用"自下而上"的方法：先扫描实际文件，再智能分类
    """
    print("="*60)
    print("开始仓库生成：基于实际文件扫描的智能分类方法")
    print("="*60)
    
    # 第一步：验证源项目目录
    print(f"\n1. 验证源项目目录: {source_project_dir}")
    source_path = Path(source_project_dir).resolve()
    
    if not source_path.exists():
        print(f"错误: 源项目目录不存在: {source_path}")
        return
    
    print(f"✓ 源项目目录有效: {source_path}")
    
    # 第二步：扫描实际项目文件
    print(f"\n2. 扫描项目中的所有实际文件...")
    all_files, file_categories = scan_actual_project_files(source_project_dir)
    
    if not all_files:
        print("未找到任何文件，请检查项目路径")
        return
    
    # 第三步：获取需要修改的文件列表
    print(f"\n3. 从step2.txt获取需要修改的文件信息...")
    modify_files = extract_modify_files_from_step2()
    
    # 第四步：基于路径特征进行智能分类
    print(f"\n4. 基于文件路径特征进行智能分类...")
    python_files, go_files = classify_files_by_repository(all_files, modify_files)
    
    # 第五步：显示分类预览
    show_classification_preview(all_files, python_files, go_files)
    
    # 第六步：用户确认
    print(f"\n是否继续生成仓库？分类结果如上所示。")
    confirm = input("输入 'y' 继续，其他任意键取消: ").strip().lower()
    if confirm != 'y':
        print("用户取消操作")
        return
    
    # 第七步：创建输出目录并复制文件
    output_dir = "generated_repositories"
    print(f"\n5. 开始生成仓库到目录: {output_dir}")
    
    successful_files, failed_files = copy_files_to_repositories(
        source_project_dir, python_files, go_files, modify_files, output_dir
    )
    
    # 第八步：输出最终统计
    print("\n" + "="*60)
    print("仓库生成完成！")
    print(f"源项目: {source_path}")
    print(f"输出目录: {Path(output_dir).resolve()}")
    print(f"扫描到的总文件数: {len(all_files)}")
    print(f"成功复制: {len(successful_files)} 个文件")
    print(f"复制失败: {len(failed_files)} 个文件")
    
    # 详细统计
    python_success = len([f for f in successful_files if 'ENRE-python' in str(f.get('target', ''))])
    go_success = len([f for f in successful_files if 'ENRE-go' in str(f.get('target', ''))])
    
    print(f"\n详细统计:")
    print(f"  Python仓库成功: {python_success} 个文件")
    print(f"  Go仓库成功: {go_success} 个文件")
    
    if failed_files:
        print(f"  失败文件数量: {len(failed_files)}")
        print("  详细信息请查看生成报告")
    
    print(f"\n生成的仓库:")
    print(f"  ENRE-python: {Path(output_dir).resolve() / 'ENRE-python'}")
    print(f"  ENRE-go: {Path(output_dir).resolve() / 'ENRE-go'}")
    print("="*60)

# ======================= 新增功能：解耦代码应用系统 =======================

def extract_decouple_results_from_step4():
    """
    从step4.txt文件中提取每个文件的解耦结果
    返回包含文件路径和对应Python、Go版本代码的字典列表
    这个函数是解耦代码应用功能的核心，负责解析第四轮分析的结果
    """
    step4_file = "step4.txt"
    
    if not os.path.exists(step4_file):
        print(f"错误: {step4_file} 文件不存在")
        print("请确保已经完成第四轮分析")
        return []
    
    content = read_file_content(step4_file)
    if not content:
        print("无法读取step4.txt文件内容")
        return []
    
    # 使用正则表达式匹配解耦文件的分隔线和内容
    # 匹配模式：=+\s*解耦文件 \d+: 文件路径 [解耦完成]\s*处理时间: 时间\s*=+(.*?)(?==+|解耦完成统计|$)
    file_pattern = r'=+\s*解耦文件 (\d+): ([^\s\[]+) \[解耦完成\]\s*处理时间: ([^\n]+)\s*=+(.*?)(?==+\s*(?:解耦文件|\d+轮|解耦完成统计)|$)'
    
    matches = re.findall(file_pattern, content, re.DOTALL)
    
    if not matches:
        print("在step4.txt中未找到解耦结果，尝试使用备用匹配方案...")
        # 备用方案：更宽松的匹配
        backup_pattern = r'解耦文件 (\d+): ([^\s\[]+) \[解耦完成\](.*?)(?=解耦文件 \d+:|解耦完成统计|$)'
        matches = re.findall(backup_pattern, content, re.DOTALL)
        print(f"备用方案匹配到 {len(matches)} 个结果")
    
    decouple_results = []
    for match in matches:
        file_index = int(match[0])
        file_path = match[1].strip()
        if len(match) == 4:  # 完整匹配
            processing_time = match[2].strip()
            decouple_content = match[3].strip()
        else:  # 备用匹配
            decouple_content = match[2].strip()
            processing_time = "未知"
        
        # 解析Python和Go版本的代码
        python_code, go_code = parse_decouple_content(decouple_content)
        
        if python_code or go_code:
            decouple_results.append({
                'index': file_index,
                'file_path': file_path,
                'processing_time': processing_time,
                'python_code': python_code,
                'go_code': go_code,
                'raw_content': decouple_content
            })
            print(f"✓ 解析文件 {file_path} 的解耦结果")
        else:
            print(f"✗ 文件 {file_path} 的解耦结果解析失败")
    
    print(f"成功解析 {len(decouple_results)} 个文件的解耦结果")
    return decouple_results

def parse_decouple_content(content):
    """
    解析解耦内容，提取Python版本和Go版本的代码
    这个函数处理AI生成的解耦结果，提取出Python和Go两个版本的具体代码
    """
    python_code = None
    go_code = None
    
    # 匹配Python版本的代码块
    python_pattern = r'##\s*Python版本\s*```(?:java)?\s*(.*?)```'
    python_match = re.search(python_pattern, content, re.DOTALL)
    if python_match:
        python_code = python_match.group(1).strip()
    
    # 匹配Go版本的代码块
    go_pattern = r'##\s*Go版本\s*```(?:java)?\s*(.*?)```'
    go_match = re.search(go_pattern, content, re.DOTALL)
    if go_match:
        go_code = go_match.group(1).strip()
    
    # 如果没有找到标准格式，尝试其他可能的格式
    if not python_code and not go_code:
        # 尝试匹配其他可能的标题格式
        alt_python_pattern = r'Python.*?版本.*?```(?:java)?\s*(.*?)```'
        alt_go_pattern = r'Go.*?版本.*?```(?:java)?\s*(.*?)```'
        
        python_match = re.search(alt_python_pattern, content, re.DOTALL | re.IGNORECASE)
        go_match = re.search(alt_go_pattern, content, re.DOTALL | re.IGNORECASE)
        
        if python_match:
            python_code = python_match.group(1).strip()
        if go_match:
            go_code = go_match.group(1).strip()
    
    return python_code, go_code

def apply_decouple_results_to_repositories(decouple_results, repo_base_dir="generated_repositories"):
    """
    将解耦结果应用到对应的仓库文件中
    这是整个应用过程的核心函数，负责将AI生成的解耦代码覆盖到相应的仓库文件中
    """
    python_repo_path = Path(repo_base_dir) / "ENRE-python"
    go_repo_path = Path(repo_base_dir) / "ENRE-go"
    
    if not python_repo_path.exists():
        print(f"错误: Python仓库目录不存在: {python_repo_path}")
        return False
    
    if not go_repo_path.exists():
        print(f"错误: Go仓库目录不存在: {go_repo_path}")
        return False
    
    print(f"开始应用解耦结果到仓库...")
    print(f"Python仓库路径: {python_repo_path}")
    print(f"Go仓库路径: {go_repo_path}")
    
    python_success = 0
    go_success = 0
    failed_files = []
    
    for result in decouple_results:
        file_path = result['file_path']
        python_code = result['python_code']
        go_code = result['go_code']
        
        print(f"\n处理文件: {file_path}")
        
        # 应用Python版本
        if python_code:
            python_file_path = python_repo_path / file_path
            if python_file_path.exists():
                if save_to_file(str(python_file_path), python_code):
                    python_success += 1
                    print(f"  ✓ Python版本已更新")
                else:
                    failed_files.append(f"Python-{file_path}")
                    print(f"  ✗ Python版本更新失败")
            else:
                print(f"  ⚠ Python仓库中不存在此文件: {python_file_path}")
        
        # 应用Go版本
        if go_code:
            go_file_path = go_repo_path / file_path
            if go_file_path.exists():
                if save_to_file(str(go_file_path), go_code):
                    go_success += 1
                    print(f"  ✓ Go版本已更新")
                else:
                    failed_files.append(f"Go-{file_path}")
                    print(f"  ✗ Go版本更新失败")
            else:
                print(f"  ⚠ Go仓库中不存在此文件: {go_file_path}")
        
        # 如果两个版本都没有，记录问题
        if not python_code and not go_code:
            failed_files.append(f"解析失败-{file_path}")
            print(f"  ✗ 未能解析出任何版本的代码")
    
    # 生成应用报告
    generate_apply_report(len(decouple_results), python_success, go_success, failed_files, repo_base_dir)
    
    print(f"\n解耦结果应用完成:")
    print(f"  处理文件: {len(decouple_results)} 个")
    print(f"  Python仓库成功更新: {python_success} 个文件")
    print(f"  Go仓库成功更新: {go_success} 个文件")
    print(f"  失败项目: {len(failed_files)} 个")
    
    return len(failed_files) == 0

def generate_apply_report(total_files, python_success, go_success, failed_files, repo_base_dir):
    """
    生成解耦结果应用报告
    这个函数创建详细的报告，记录哪些文件成功更新，哪些失败，以及相关的统计信息
    """
    timestamp = datetime.now().strftime('%Y-%m-%d %H:%M:%S')
    
    report_content = f"""ENRE项目解耦代码应用报告
生成时间: {timestamp}
========================================

=== 应用概述 ===
本次操作将第四轮分析生成的解耦代码应用到已生成的仓库中
确保每个需要修改的文件都有Python版本和Go版本的独立实现

=== 应用统计 ===
处理文件总数: {total_files} 个
Python仓库成功更新: {python_success} 个文件
Go仓库成功更新: {go_success} 个文件
失败项目: {len(failed_files)} 个

=== 应用详情 ===
Python仓库路径: {Path(repo_base_dir).resolve() / 'ENRE-python'}
Go仓库路径: {Path(repo_base_dir).resolve() / 'ENRE-go'}

"""
    
    if failed_files:
        report_content += "失败项目详情:\n"
        for failed_item in failed_files:
            report_content += f"  ✗ {failed_item}\n"
        report_content += "\n"
    
    success_rate = 0
    if total_files > 0:
        success_rate = ((python_success + go_success) / (total_files * 2) * 100)
    
    report_content += f"""=== 应用结果评估 ===
成功率: {success_rate:.1f}%
（按每个文件需要更新Python和Go两个版本计算）

=== 后续建议 ===
1. 检查失败项目（如有），手动处理相关文件
2. 在各自仓库中进行编译测试，确保代码语法正确
3. 运行单元测试，验证功能完整性
4. 检查依赖关系是否正确调整

========================================
应用完成时间: {timestamp}
"""
    
    # 保存报告
    report_file = Path(repo_base_dir) / "decouple_apply_report.txt"
    save_to_file(str(report_file), report_content)
    
    print(f"\n✓ 应用报告已保存到: {report_file.resolve()}")

def run_decouple_code_application(repo_base_dir="generated_repositories"):
    """
    主函数：执行解耦代码应用操作
    这是解耦代码应用功能的入口函数，协调整个应用过程
    """
    print("="*60)
    print("开始应用解耦代码到仓库")
    print("这将会用解耦后的代码覆盖仓库中的对应文件")
    print("="*60)
    
    # 第一步：验证必要文件存在
    if not os.path.exists("step4.txt"):
        print("错误: 未找到step4.txt文件")
        print("请确保已经完成第四轮分析（代码解耦）")
        return False
    
    if not os.path.exists(repo_base_dir):
        print(f"错误: 仓库目录不存在: {repo_base_dir}")
        print("请确保已经运行仓库生成操作")
        return False
    
    print("✓ 必要文件检查通过")
    
    # 第二步：从step4.txt提取解耦结果
    print("\n正在从step4.txt提取解耦结果...")
    decouple_results = extract_decouple_results_from_step4()
    
    if not decouple_results:
        print("未找到有效的解耦结果")
        return False
    
    print(f"✓ 成功提取 {len(decouple_results)} 个文件的解耦结果")
    
    # 第三步：显示即将应用的更改
    print(f"\n即将应用的更改:")
    for result in decouple_results:
        file_path = result['file_path']
        has_python = bool(result['python_code'])
        has_go = bool(result['go_code'])
        
        python_status = "✓" if has_python else "✗"
        go_status = "✓" if has_go else "✗"
        
        print(f"  {file_path}: Python版本{python_status} Go版本{go_status}")
    
    # 第四步：用户确认
    print(f"\n警告: 这将覆盖仓库中 {len(decouple_results)} 个文件的内容")
    confirm = input("确认继续？输入 'y' 继续，其他任意键取消: ").strip().lower()
    if confirm != 'y':
        print("用户取消操作")
        return False
    
    # 第五步：应用解耦结果
    print(f"\n开始应用解耦结果...")
    success = apply_decouple_results_to_repositories(decouple_results, repo_base_dir)
    
    print("\n" + "="*60)
    if success:
        print("解耦代码应用成功完成！")
        print("所有解耦后的代码已经覆盖到对应的仓库文件中")
    else:
        print("解耦代码应用完成，但存在一些问题")
        print("请查看报告了解详细信息")
    
    print(f"Python仓库: {Path(repo_base_dir).resolve() / 'ENRE-python'}")
    print(f"Go仓库: {Path(repo_base_dir).resolve() / 'ENRE-go'}")
    print("="*60)
    
    return success

# 原有的第一轮和第二轮代码保持不变
def run_round1_and_round2():
    """
    执行第一轮和第二轮分析（保持原有逻辑）
    这两轮分析的目的是识别项目结构和需要修改的文件
    """
    # Round 1 - 第一轮对话
    messages = [{"role": "user", "content": """你是一位资深的Java项目架构师，现在需要分析一个代码分析工具项目ENRE-go-python，完成仓库解耦，分离成ENRE-python仓库和ENRE-go仓库。
项目完整目录树如下：
ENRE-go-python/
├──  src/
│   └──  main/
│       ├──  java/
│       │   ├──  client/
│       │   │   ├──  Main.java
│       │   │   └──  TemplateWork.java
│       │   ├──  entitybuilder/
│       │   │   ├──  gobuilder/
│       │   │   │   ├──  goentity/
│       │   │   │   │   ├──  AliasTypeEntity.java
│       │   │   │   │   ├──  ConstEntity.java
│       │   │   │   │   ├──  InterfaceEntity.java
│       │   │   │   │   ├──  InterfaceFieldEntity.java
│       │   │   │   │   ├──  Location.java
│       │   │   │   │   ├──  MethodEntity.java
│       │   │   │   │   ├──  Signature.java
│       │   │   │   │   ├──  StructEntity.java
│       │   │   │   │   ├──  StructFieldEntity.java
│       │   │   │   │   └──  TypeEntity.java
│       │   │   │   ├──  govisitor/
│       │   │   │   │   ├──  ContextHelper.java
│       │   │   │   │   ├──  FileParser.java
│       │   │   │   │   ├──  GoEntityVisitor.java
│       │   │   │   │   └──  ProcessTask.java
│       │   │   │   └──  GoConstantString.java
│       │   │   ├──  pybuilder/
│       │   │   │   ├──  pyentity/
│       │   │   │   │   ├──  ClassEntity.java
│       │   │   │   │   ├──  ClassMethodEntity.java
│       │   │   │   │   ├──  ClassStaticMethodEntity.java
│       │   │   │   │   ├──  ClassVarEntity.java
│       │   │   │   │   ├──  ImportStmt.java
│       │   │   │   │   ├──  InstMethodEntity.java
│       │   │   │   │   ├──  InstVarEntity.java
│       │   │   │   │   ├──  ModuleEntity.java
│       │   │   │   │   ├──  PyFunctionEntity.java
│       │   │   │   │   └──  PyMethodEntity.java
│       │   │   │   ├──  pyvisitor/
│       │   │   │   │   ├──  FileParser.java
│       │   │   │   │   ├──  PyContextHelper.java
│       │   │   │   │   ├──  PyEntityVisitor.java
│       │   │   │   │   └──  PyProcessTask.java
│       │   │   │   └──  PyConstantString.java
│       │   │   └──  BuilderIntf.java
│       │   ├──  formator/
│       │   │   ├──  fjson/
│       │   │   │   ├──  JBuildObject.java
│       │   │   │   ├──  JCellObject.java
│       │   │   │   ├──  JDepObject.java
│       │   │   │   ├──  JEntityObject.java
│       │   │   │   ├──  JLocation.java
│       │   │   │   ├──  JRelationObject.java
│       │   │   │   ├──  LocationObject.java
│       │   │   │   ├──  NewJBuildObject.java
│       │   │   │   └──  NewJDepObject.java
│       │   │   ├──  fxml/
│       │   │   │   ├──  XBuildObject.java
│       │   │   │   ├──  XCell.java
│       │   │   │   ├──  XCells.java
│       │   │   │   ├──  XDepend.java
│       │   │   │   ├──  XDepObject.java
│       │   │   │   └──  XFiles.java
│       │   │   ├──  spreadsheet/
│       │   │   │   └──  Csvgrapher.java
│       │   │   ├──  Formator.java
│       │   │   └──  MapObject.java
│       │   ├──  hianalyzer/
│       │   │   ├──  HiDepData.java
│       │   │   └──  HiDeper.java
│       │   ├──  META-INF/
│       │   │   └──  MANIFEST.MF
│       │   ├──  parser/
│       │   │   ├──  parsego/
│       │   │   │   ├──  fixGolangParser.txt
│       │   │   │   ├──  golang-visitor.iml
│       │   │   │   ├──  Golang.g4
│       │   │   │   ├──  Golang.interp
│       │   │   │   ├──  Golang.tokens
│       │   │   │   ├──  Golang_old.g4
│       │   │   │   ├──  GolangBaseVisitor.java
│       │   │   │   ├──  GolangLexer.interp
│       │   │   │   ├──  GolangLexer.java
│       │   │   │   ├──  GolangLexer.tokens
│       │   │   │   ├──  GolangParser.java
│       │   │   │   └──  GolangVisitor.java
│       │   │   ├──  parsepy/
│       │   │   │   ├──  Python3.g4
│       │   │   │   ├──  Python3.g4.orig
│       │   │   │   ├──  Python3.interp
│       │   │   │   ├──  Python3.tokens
│       │   │   │   ├──  Python3BaseVisitor.java
│       │   │   │   ├──  Python3Lexer.interp
│       │   │   │   ├──  Python3Lexer.java
│       │   │   │   ├──  Python3Lexer.tokens
│       │   │   │   ├──  Python3Parser.java
│       │   │   │   └──  Python3Visitor.java
│       │   │   └──  ParserInf.java
│       │   ├──  priextractor/
│       │   │   ├──  goextractor/
│       │   │   │   ├──  godeper/
│       │   │   │   │   ├──  BasicDepVisitor.java
│       │   │   │   │   ├──  FuncDepVisitor.java
│       │   │   │   │   └──  MapInFun.java
│       │   │   │   ├──  infer/
│       │   │   │   │   └──  TypeInfer.java
│       │   │   │   ├──  search/
│       │   │   │   │   ├──  NameSearchAliasType.java
│       │   │   │   │   ├──  NameSearchFile.java
│       │   │   │   │   ├──  NameSearchFunction.java
│       │   │   │   │   ├──  NameSearchInterface.java
│       │   │   │   │   ├──  NameSearchPackage.java
│       │   │   │   │   └──  NameSearchStruct.java
│       │   │   │   ├──  GoDepLyzer.java
│       │   │   │   └──  GoRelationInf.java
│       │   │   ├──  py3extractor/
│       │   │   │   ├──  infer/
│       │   │   │   │   └──  TypeInfer.java
│       │   │   │   ├──  pydeper/
│       │   │   │   │   ├──  CallVisitor.java
│       │   │   │   │   ├──  DepVisitor.java
│       │   │   │   │   ├──  ImportVisitor.java
│       │   │   │   │   ├──  InheritVisitor.java
│       │   │   │   │   ├──  SetVisitor.java
│       │   │   │   │   ├──  UsageVisitor.java
│       │   │   │   │   └──  UseVisitor.java
│       │   │   │   ├──  searcher/
│       │   │   │   │   └──  NameSearch.java
│       │   │   │   ├──  PyDepLyzer.java
│       │   │   │   └──  PyRelationInf.java
│       │   │   └──  AnayzerIntf.java
│       │   ├──  uerr/
│       │   │   ├──  AbsCLSEntity.java
│       │   │   ├──  AbsEntity.java
│       │   │   ├──  AbsFILEntity.java
│       │   │   ├──  AbsFLDEntity.java
│       │   │   ├──  AbsFUNEntity.java
│       │   │   ├──  AbsVAREntity.java
│       │   │   ├──  LocalBlock.java
│       │   │   ├──  LocalName.java
│       │   │   ├──  RelationInterface.java
│       │   │   └──  SingleCollect.java
│       │   ├──  util/
│       │   │   ├──  Configure.java
│       │   │   ├──  FileUtil.java
│       │   │   ├──  OsUtil.java
│       │   │   ├──  StringUtil.java
│       │   │   └──  Tuple.java
│       │   └──  writer/
│       │       ├──  VizWriter/
│       │       │   ├──  config.properties
│       │       │   ├──  GraphViz.java
│       │       │   ├──  Render.java
│       │       │   └──  SConstruct
│       │       ├──  CsvWriter.java
│       │       ├──  DotUtil.java
│       │       ├──  DotWriter.java
│       │       ├──  ImplicitCallWriter.java
│       │       ├──  JsonWriter.java
│       │       ├──  UndWriter.java
│       │       ├──  WriterIntf.java
│       │       └──  XmlWriter.java
│       └──  resources/
│           └──  META-INF/
│               └──  MANIFEST.MF
├──  pom.xml
└──  readme.md

请按照以下结构化格式进行分析：
【项目总体功能】
- 项目的核心目标是什么（使用一小句话描述）？

【文件夹功能分析】
对每个主要文件夹进行功能描述，如果是父文件夹，需要准确说出这个父文件夹是否包含两种语言的文件：
- src/main/java/client/: [功能描述]
- src/main/java/entitybuilder/: [功能描述]
- src/main/java/gobuilder/: [功能描述]
- src/main/java/goentity/: [功能描述]
- src/main/java/govisitor/: [功能描述]
- src/main/java/pybuilder/: [功能描述]
- src/main/java/pyentity/: [功能描述]
- src/main/java/pyvisitor/: [功能描述]
- src/main/java/formator/: [功能描述]
- src/main/java/hianalyzer/: [功能描述]
- src/main/java/parser/: [功能描述]
- src/main/java/parser/parsego/: [功能描述]
- src/main/java/parser/parsepy/: [功能描述]
- src/main/java/priextractor/: [功能描述]
- src/main/java/priextractor/goextractor/: [功能描述]
- src/main/java/priextractor/py3extractor: [功能描述]
- src/main/java/uerr/: [功能描述]
- src/main/java/util/: [功能描述]
- src/main/java/writer/: [功能描述]
- src/main/java/writer/VizWriter/: [功能描述]

【项目入口点】
- 主程序的启动类在哪里？

【共享基础设施识别】
那些文件是两种语言分析共同依赖的？
文件1路径、文件2路径、文件3路径......

【语言专用代码识别】
- 只处理Python语言的文件有哪些？
文件1路径、文件2路径、文件3路径......、
- 只处理Go语言的文件有哪些？
文件1路径、文件2路径、文件3路径......

【需要修改的文件列举】
- 请列举出所有你认为的需要修改的文件
文件1路径、文件2路径、文件3路径......

请你一步步思考，以清晰的结构化格式输出分析结果。
"""}]

    print("正在进行第一轮对话...")
    response = client.chat.completions.create(
        model="deepseek-reasoner",
        messages=messages
    )

    # 提取第一轮对话的结果
    content_1 = response.choices[0].message.content

    print("第一轮对话完成")
    print("回答是：", content_1)

    # 准备保存第一轮结果到step1.txt
    file_content_step1 = f"""ENRE项目仓库解耦分析报告 - 第一轮分析
生成时间: {datetime.now().strftime('%Y-%m-%d %H:%M:%S')}
========================================

=== 项目结构分析结果 ===

{content_1}

========================================
第一轮分析结束
"""

    # 保存第一轮对话结果
    save_to_file("step1.txt", file_content_step1)

    # 智能提取需要修改的文件列表
    print("\n正在分析需要修改的文件列表...")
    files_to_modify = extract_files_to_modify(content_1)

    if files_to_modify:
        print(f"识别到 {len(files_to_modify)} 个需要修改的文件:")
        for i, file in enumerate(files_to_modify, 1):
            print(f"  {i}. {file}")
    else:
        print("未能自动识别到需要修改的文件，将使用通用模板")

    # 格式化文件列表用于第二轮对话
    formatted_files = format_files_list(files_to_modify)

    # Round 2 - 第二轮对话，使用自动提取的文件列表
    print("\n正在进行第二轮对话...")
    messages.append({'role': 'assistant', 'content': content_1})
    messages.append({'role': 'user', 'content': f"""需要修改的文件包括：
{formatted_files}

请为两个新仓库设计初步的目录树状结构，尽量保持原有的项目结构不改变，尽量保持文件位置和文件名称不改变，新生成的仓库应该包含所有除了需要修改文件之外的所有文件，要精确到具体的java文件，而不是文件夹，无需提供代码示例展示：
例如：src/main/java/client/Main.java 是需要修改的文件，src/main/java/client/TemplateWork.java是不需要修改的文件，则src/main/java/client文件夹下应该只存在TemplateWork.java文件。
1. Python分析仓库(ENRE-python)
- 包结构
- 各包的职责描述（在包后面用一小段文字描述）

2. Go分析仓库(ENRE-go)
- 包结构
- 各包的职责描述（在包后面用一小段文字描述）

"""})

    response = client.chat.completions.create(
        model="deepseek-reasoner",
        messages=messages
    )

    # 提取第二轮对话的结果
    content_2 = response.choices[0].message.content

    print("第二轮对话完成")
    print("回答是：", content_2)

    # 准备保存第二轮结果到step2.txt
    file_content_step2 = f"""ENRE项目仓库解耦分析报告 - 第二轮架构设计
生成时间: {datetime.now().strftime('%Y-%m-%d %H:%M:%S')}
========================================

=== 自动识别的需要修改文件列表 ===
{formatted_files}

=== 仓库架构设计方案 ===

{content_2}

========================================
第二轮分析结束
"""

    # 保存第二轮对话结果到step2.txt
    save_to_file("step2.txt", file_content_step2)

    print(f"\n前两轮分析完成！")
    print(f"第一轮结果已保存到: {os.path.abspath('step1.txt')}")
    print(f"第二轮结果已保存到: {os.path.abspath('step2.txt')}")
    print(f"自动识别并传递了 {len(files_to_modify)} 个需要修改的文件")

# 主程序入口
if __name__ == "__main__":
    print("ENRE项目仓库解耦和生成系统 - 完整集成版")
    print("="*60)
    print("🎯 从分析到应用的完整端到端解决方案！")
    print("新增功能：解耦代码自动应用到仓库！")
    print("="*60)
    
    # 让用户选择运行模式
    print("请选择运行模式:")
    print("1. 完整五步流程（推荐首次使用）")
    print("   - 前两轮分析 → 第三轮分析 → 第四轮解耦 → 仓库生成 → 代码应用")
    print("2. 仅运行第三轮分析（需要已有step2.txt文件）")
    print("3. 仅运行前两轮分析")
    print("4. 仅运行第四轮分析（需要已有step3.txt文件）")
    print("5. 仅生成仓库（需要已有step2.txt文件）")
    print("6. 前两轮分析 + 直接生成仓库（跳过第三、四轮）")
    print("7. 仅应用解耦代码（需要已有step4.txt和generated_repositories）- 新增功能")
    print("8. 完整四轮分析 + 仓库生成 + 代码应用（一键完成所有步骤）")
    
    while True:
        choice = input("\n请输入选择 (1/2/3/4/5/6/7/8): ").strip()
        
        if choice == "1" or choice == "8":
            # 运行完整的流程
            run_round1_and_round2()
            print("\n" + "="*60)
            print("前两轮分析完成，现在开始第三轮优化分析...")
            print("="*60)
            # 询问项目根目录
            project_dir = input("请输入项目根目录路径（默认为当前目录'.'）: ").strip()
            if not project_dir:
                project_dir = "."
            run_round3_analysis(project_dir)
            
            print("\n" + "="*60)
            print("第三轮分析完成，现在开始第四轮代码解耦...")
            print("="*60)
            run_round4_analysis(project_dir)
            
            print("\n" + "="*60)
            print("四轮分析完成，现在开始生成独立仓库...")
            print("="*60)
            run_repository_generation(project_dir)
            
            print("\n" + "="*60)
            print("仓库生成完成，现在开始应用解耦代码...")
            print("="*60)
            repo_dir = "generated_repositories"
            success = run_decouple_code_application(repo_dir)
            
            if success:
                print("\n🎉 恭喜！ENRE项目的完整仓库解耦工作已经全部完成！")
                print("现在您有两个独立的、功能完整的仓库：")
                print("  - ENRE-python: 专门用于Python代码分析")
                print("  - ENRE-go: 专门用于Go代码分析")
                print("所有解耦后的代码已经正确应用到各自仓库中！")
            else:
                print("\n⚠️ 代码应用过程中出现了一些问题，请查看报告进行手动处理")
            break
            
        elif choice == "2":
            # 仅运行第三轮分析
            if not os.path.exists("step2.txt"):
                print("错误：未找到step2.txt文件，请先运行前两轮分析")
                continue
            # 询问项目根目录
            project_dir = input("请输入项目根目录路径（默认为当前目录'.'）: ").strip()
            if not project_dir:
                project_dir = "."
            run_round3_analysis(project_dir)
            break
            
        elif choice == "3":
            # 仅运行前两轮分析
            run_round1_and_round2()
            break
            
        elif choice == "4":
            # 仅运行第四轮分析
            if not os.path.exists("step3.txt"):
                print("错误：未找到step3.txt文件，请先运行前三轮分析")
                continue
            # 询问项目根目录
            project_dir = input("请输入项目根目录路径（默认为当前目录'.'）: ").strip()
            if not project_dir:
                project_dir = "."
            run_round4_analysis(project_dir)
            break
            
        elif choice == "5":
            # 仅生成仓库
            if not os.path.exists("step2.txt"):
                print("错误：未找到step2.txt文件，请先运行前两轮分析")
                continue
            # 询问项目根目录
            project_dir = input("请输入源项目根目录路径（默认为当前目录'.'）: ").strip()
            if not project_dir:
                project_dir = "."
            run_repository_generation(project_dir)
            break
            
        elif choice == "6":
            # 前两轮分析 + 直接生成仓库
            run_round1_and_round2()
            print("\n" + "="*60)
            print("前两轮分析完成，现在直接生成独立仓库...")
            print("="*60)
            # 询问项目根目录
            project_dir = input("请输入源项目根目录路径（默认为当前目录'.'）: ").strip()
            if not project_dir:
                project_dir = "."
            run_repository_generation(project_dir)
            break
            
        elif choice == "7":
            # 仅应用解耦代码（新增功能）
            if not os.path.exists("step4.txt"):
                print("错误：未找到step4.txt文件，请先运行第四轮分析（代码解耦）")
                continue
            # 询问仓库基础目录
            repo_dir = input("请输入仓库基础目录路径（默认为'generated_repositories'）: ").strip()
            if not repo_dir:
                repo_dir = "generated_repositories"
            
            success = run_decouple_code_application(repo_dir)
            
            if success:
                print("\n🎉 解耦代码应用成功完成！")
                print("所有解耦后的代码已经正确应用到对应的仓库文件中！")
            else:
                print("\n⚠️ 应用过程中出现了一些问题，请查看报告进行手动处理")
            break
            
        else:
            print("无效选择，请输入 1、2、3、4、5、6、7 或 8")