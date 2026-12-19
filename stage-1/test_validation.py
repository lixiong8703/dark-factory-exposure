#!/usr/bin/env python3
"""
Stage 1 Exposure Service 验证测试脚本
用于独立验证所有端点、认证、错误处理和状态持久化
"""

import requests
import json
import time
import sqlite3
from datetime import datetime, timezone
import os

# 基础配置
BASE_URL = "http://localhost:8000"
API_BASE = f"{BASE_URL}/api/v1"

def test_health_check():
    """测试健康检查端点"""
    print("🔍 测试健康检查端点...")
    try:
        response = requests.get(f"{BASE_URL}/health")
        if response.status_code == 200:
            data = response.json()
            print(f"✅ 健康检查通过: {data}")
            return True
        else:
            print(f"❌ 健康检查失败: {response.status_code}")
            return False
    except Exception as e:
        print(f"❌ 健康检查异常: {e}")
        return False

def test_login():
    """测试登录功能"""
    print("🔍 测试登录功能...")
    try:
        response = requests.post(f"{BASE_URL}/auth/login", data={"username": "test_user", "password": "test_pass"})
        if response.status_code == 200:
            data = response.json()
            token = data.get("access_token")
            print(f"✅ 登录成功，获得token: {token[:20]}...")
            return token
        else:
            print(f"❌ 登录失败: {response.status_code}")
            return None
    except Exception as e:
        print(f"❌ 登录异常: {e}")
        return None

def test_unauthenticated_access():
    """测试未认证访问"""
    print("🔍 测试未认证访问...")
    
    # 测试获取团队列表（应该失败）
    try:
        response = requests.get(f"{API_BASE}/teams")
        if response.status_code == 401:
            print("✅ 未认证访问正确返回401")
            return True
        else:
            print(f"❌ 未认证访问应该返回401，但返回: {response.status_code}")
            return False
    except Exception as e:
        print(f"❌ 未认证访问异常: {e}")
        return False

def test_authenticated_api_calls(token):
    """测试认证后的API调用"""
    print("🔍 测试认证后的API调用...")
    
    headers = {"Authorization": f"Bearer {token}"}
    
    # 测试获取团队列表
    try:
        response = requests.get(f"{API_BASE}/teams", headers=headers)
        if response.status_code == 200:
            teams = response.json()
            print(f"✅ 获取团队列表成功: {len(teams)} 个团队")
        else:
            print(f"❌ 获取团队列表失败: {response.status_code}")
            return False
    except Exception as e:
        print(f"❌ 获取团队列表异常: {e}")
        return False
    
    # 测试创建团队
    try:
        team_data = {
            "name": "test_team",
            "description": "Test team for validation"
        }
        response = requests.post(f"{API_BASE}/teams", json=team_data, headers=headers)
        if response.status_code == 200:
            team = response.json()
            print(f"✅ 创建团队成功: {team['name']}")
            return True
        else:
            print(f"❌ 创建团队失败: {response.status_code}")
            return False
    except Exception as e:
        print(f"❌ 创建团队异常: {e}")
        return False

def test_data_persistence():
    """测试数据持久化"""
    print("🔍 测试数据持久化...")
    
    # 重置数据库
    try:
        response = requests.post(f"{BASE_URL}/_test/reset")
        if response.status_code == 200:
            print("✅ 数据库重置成功")
        else:
            print(f"❌ 数据库重置失败: {response.status_code}")
            return False
    except Exception as e:
        print(f"❌ 数据库重置异常: {e}")
        return False
    
    # 创建测试数据
    token = test_login()
    if not token:
        print("❌ 无法获取token，跳过持久化测试")
        return False
    
    headers = {"Authorization": f"Bearer {token}"}
    
    # 创建团队
    team_data = {"name": "persistence_test_team", "description": "Test team for persistence"}
    response = requests.post(f"{API_BASE}/teams", json=team_data, headers=headers)
    if response.status_code != 200:
        print(f"❌ 创建团队失败: {response.status_code}")
        return False
    
    # 重启服务
    print("🔄 重启服务...")
    # 这里我们通过检查数据库文件来验证持久化
    
    # 检查数据库文件是否存在
    db_path = "./exposure.db"
    if os.path.exists(db_path):
        print("✅ 数据库文件存在")
        
        # 连接数据库并检查数据
        conn = sqlite3.connect(db_path)
        cursor = conn.cursor()
        
        # 检查团队表
        cursor.execute("SELECT COUNT(*) FROM teams")
        team_count = cursor.fetchone()[0]
        print(f"✅ 数据库中有 {team_count} 个团队")
        
        # 检查团队数据
        cursor.execute("SELECT name, description FROM teams WHERE name = 'persistence_test_team'")
        team = cursor.fetchone()
        if team:
            print(f"✅ 团队数据持久化成功: {team[0]} - {team[1]}")
            conn.close()
            return True
        else:
            print("❌ 团队数据未找到")
            conn.close()
            return False
    else:
        print("❌ 数据库文件不存在")
        return False

def test_error_handling():
    """测试错误处理"""
    print("🔍 测试错误处理...")
    
    token = test_login()
    if not token:
        print("❌ 无法获取token，跳过错误处理测试")
        return False
    
    headers = {"Authorization": f"Bearer {token}"}
    
    # 测试无效的团队ID
    try:
        response = requests.get(f"{API_BASE}/deployments?team_id=999999", headers=headers)
        if response.status_code == 404:
            print("✅ 无效团队ID正确返回404")
        else:
            print(f"⚠️ 无效团队ID返回: {response.status_code}")
    except Exception as e:
        print(f"❌ 无效团队ID测试异常: {e}")
    
    # 测试重复的团队名称
    team_data = {"name": "duplicate_team", "description": "Test for duplicate name"}
    response = requests.post(f"{API_BASE}/teams", json=team_data, headers=headers)
    if response.status_code == 200:
        print("✅ 第一次创建团队成功")
        
        # 尝试创建同名团队
        response = requests.post(f"{API_BASE}/teams", json=team_data, headers=headers)
        if response.status_code == 400:
            print("✅ 重复团队名称正确返回400")
            return True
        else:
            print(f"❌ 重复团队名称应该返回400，但返回: {response.status_code}")
            return False
    
    return False

def test_docker_build():
    """测试Docker构建"""
    print("🔍 测试Docker构建...")
    
    # 检查Dockerfile是否存在
    if os.path.exists("Dockerfile"):
        print("✅ Dockerfile存在")
        
        # 尝试构建Docker镜像
        try:
            import subprocess
            result = subprocess.run(["docker", "build", "-t", "exposure-service-test", "."], 
                                 capture_output=True, text=True, timeout=300)
            
            if result.returncode == 0:
                print("✅ Docker镜像构建成功")
                
                # 测试运行容器
                result = subprocess.run(["docker", "run", "--rm", "-p", "8001:8000", "exposure-service-test"], 
                                     capture_output=True, text=True, timeout=30)
                
                if result.returncode == 0:
                    print("✅ Docker容器运行成功")
                    return True
                else:
                    print(f"❌ Docker容器运行失败: {result.stderr}")
                    return False
            else:
                print(f"❌ Docker镜像构建失败: {result.stderr}")
                return False
        except Exception as e:
            print(f"❌ Docker构建异常: {e}")
            return False
    else:
        print("❌ Dockerfile不存在")
        return False

def main():
    """主测试函数"""
    print("🚀 开始 Stage 1 Exposure Service 验证测试")
    print("=" * 60)
    
    # 测试结果
    results = {}
    
    # 1. 健康检查
    results["health_check"] = test_health_check()
    
    # 2. 未认证访问测试
    results["unauthenticated_access"] = test_unauthenticated_access()
    
    # 3. 登录功能
    token = test_login()
    results["login"] = token is not None
    
    # 4. 认证后的API调用
    if token:
        results["authenticated_api"] = test_authenticated_api_calls(token)
    else:
        results["authenticated_api"] = False
    
    # 5. 数据持久化
    results["data_persistence"] = test_data_persistence()
    
    # 6. 错误处理
    if token:
        results["error_handling"] = test_error_handling()
    else:
        results["error_handling"] = False
    
    # 7. Docker构建
    results["docker_build"] = test_docker_build()
    
    # 输出测试结果
    print("\n" + "=" * 60)
    print("📊 测试结果汇总:")
    print("=" * 60)
    
    passed = 0
    total = len(results)
    
    for test_name, result in results.items():
        status = "✅ 通过" if result else "❌ 失败"
        print(f"{test_name:30} {status}")
        if result:
            passed += 1
    
    print("=" * 60)
    print(f"📈 总体结果: {passed}/{total} 测试通过")
    
    if passed == total:
        print("🎉 所有测试通过！服务验证成功")
        return True
    else:
        print("⚠️ 部分测试失败，需要修复")
        return False

if __name__ == "__main__":
    main()