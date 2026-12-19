# Stage 1 Exposure Service

## 构建和运行

### 构建容器
```bash
cd stage-1
docker build -t exposure-service-stage1 .
```

### 运行容器
```bash
docker run -p 8000:8000 exposure-service-stage1
```

### 开发模式（使用虚拟环境）
```bash
cd stage-1
python -m venv venv
source venv/bin/activate
pip install -r requirements.txt
python main.py
```

## API 端点

- `GET /health` - 健康检查
- `GET /_test/reset` - 重置测试数据
- `GET /_test/export` - 导出测试数据
- `POST /_test/import` - 导入测试数据
- `GET /summary` - 获取摘要信息
- `POST /teams` - 创建团队
- `GET /teams` - 获取团队列表
- `PUT /teams/{team_id}` - 更新团队
- `DELETE /teams/{team_id}` - 删除团队
- `POST /deployments` - 创建部署
- `GET /deployments` - 获取部署列表
- `PUT /deployments/{deployment_id}` - 更新部署
- `DELETE /deployments/{deployment_id}` - 删除部署
- `POST /releases` - 创建发布
- `GET /releases` - 获取发布列表
- `PUT /releases/{release_id}` - 更新发布
- `DELETE /releases/{release_id}` - 删除发布
- `POST /advisories` - 创建安全公告
- `GET /advisories` - 获取安全公告列表
- `PUT /advisories/{advisory_id}` - 更新安全公告
- `DELETE /advisories/{advisory_id}` - 删除安全公告
- `POST /deployments/{deployment_id}/scan` - 扫描部署

## 认证

所有 API 端点都需要 token 认证。支持的角色：
- feed
- scanner
- team
- ops

## 环境变量

- `DATABASE_URL` - 数据库连接字符串（默认：sqlite:///./exposure.db）
- `SECRET_KEY` - JWT 密钥（默认：your-secret-key-here）
- `DEBUG` - 调试模式（默认：false）