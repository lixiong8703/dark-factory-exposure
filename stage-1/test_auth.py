#!/usr/bin/env python3
"""
测试认证功能的脚本
"""
import requests
import json
import sys

BASE_URL = "http://localhost:8000"

def test_login():
    """测试登录功能"""
    print("🔐 测试登录功能...")
    
    login_data = {
        "username": "test_user",
        "password": "test_password"
    }
    
    try:
        response = requests.post(f"{BASE_URL}/auth/login", json=login_data)
        if response.status_code == 200:
            token_data = response.json()
            print(f"✅ 登录成功，获得token: {token_data['access_token'][:20]}...")
            return token_data['access_token']
        else:
            print(f"❌ 登录失败: {response.status_code} - {response.text}")
            return None
    except Exception as e:
        print(f"❌ 登录请求失败: {e}")
        return None

def test_api_with_token(token):
    """使用token测试API端点"""
    print("\n🔍 测试API端点（使用认证token）...")
    
    headers = {
        "Authorization": f"Bearer {token}",
        "Content-Type": "application/json"
    }
    
    # 测试健康检查
    try:
        response = requests.get(f"{BASE_URL}/health", headers=headers)
        if response.status_code == 200:
            print("✅ 健康检查端点正常")
        else:
            print(f"❌ 健康检查失败: {response.status_code}")
    except Exception as e:
        print(f"❌ 健康检查请求失败: {e}")
    
    # 测试团队列表
    try:
        response = requests.get(f"{BASE_URL}/api/v1/teams", headers=headers)
        if response.status_code == 200:
            print("✅ 团队列表端点正常")
            teams = response.json()
            print(f"   返回 {len(teams)} 个团队")
        else:
            print(f"❌ 团队列表失败: {response.status_code} - {response.text}")
    except Exception as e:
        print(f"❌ 团队列表请求失败: {e}")
    
    # 测试摘要端点
    try:
        from datetime import datetime, timezone
        test_date = datetime.now(timezone.utc).isoformat()
        response = requests.get(f"{BASE_URL}/api/v1/summary?day={test_date}", headers=headers)
        if response.status_code == 200:
            print("✅ 摘要端点正常")
            summary = response.json()
            print(f"   摘要数据: {summary}")
        else:
            print(f"❌ 摘要端点失败: {response.status_code} - {response.text}")
    except Exception as e:
        print(f"❌ 摘要端点请求失败: {e}")

def test_api_without_token():
    """测试没有token的API访问"""
    print("\n🚫 测试API端点（无认证token）...")
    
    try:
        response = requests.get(f"{BASE_URL}/api/v1/teams")
        if response.status_code == 401:
            print("✅ 正确拒绝了无token的请求")
        else:
            print(f"❌ 应该拒绝但通过了: {response.status_code}")
    except Exception as e:
        print(f"❌ 无token测试失败: {e}")

def main():
    print("🚀 开始认证功能测试...")
    
    # 启动服务（如果需要的话）
    # 这里假设服务已经在运行
    
    # 测试登录
    token = test_login()
    
    if token:
        # 测试有token的API访问
        test_api_with_token(token)
        
        # 测试无token的API访问
        test_api_without_token()
        
        print("\n🎉 认证功能测试完成！")
    else:
        print("\n❌ 认证功能测试失败！")
        sys.exit(1)

if __name__ == "__main__":
    main()