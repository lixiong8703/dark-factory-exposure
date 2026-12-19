# Stage 4 Exposure Service - Revisions, Late Scans and Accepted Risk

## 构建和运行

### 构建容器
```bash
cd stage-4
docker build -t exposure-service-stage4 .
```

### 运行容器
```bash
docker run -p 8000:8000 exposure-service-stage4
```

### 开发模式（使用虚拟环境）
```bash
cd stage-4
python -m venv venv
source venv/bin/activate
pip install -r requirements.txt
python main.py
```

## API 端点

### 基础端点（Stage 1 继续）
- `GET /health` - 健康检查
- `GET /_test/reset` - 重置测试数据
- `GET /_test/export` - 导出测试数据
- `POST /_test/import` - 导入测试数据（支持 Stage 1 格式）

### 新增端点（Stage 3）
- `POST /releases` - 创建发布（支持 requires 字段）
- `GET /exposures?as_of=<day>` - 获取历史暴露数据
- `GET /summary?as_of=<day>` - 获取历史摘要数据
- `GET /deployments/{deployment_id}?as_of=<day>` - 获取历史部署数据
- `POST /_test/import` - 导入测试数据（支持 Stage 2 格式）

### 现有端点增强
- 所有暴露相关端点现在支持生态系统字段和 via 字段
- 计划生成包含槽位计数（更新了 Rule 3 和 Rule 4）
- 版本比较支持四种生态系统
- 所有端点支持 as_of 参数进行历史数据查询

## 认证

所有 API 端点都需要 token 认证（仪表盘除外）。支持的角色：
- feed - 可以创建撤回
- scanner - 可以扫描
- team - 可以冻结自己的部署
- ops - 可以冻结所有部署

## 新增功能

### 依赖关系系统
- **requires 字段**: 发布可以声明对其他包的依赖关系
- **版本范围**: 支持 introduced 和 fixed 范围
- **依赖验证**: 自动检查部署中的依赖关系是否满足

### 顶级包和 via 字段
- **Top-level packages**: 没有其他包依赖的包
- **via 字段**: 显示暴露的包可以通过哪些顶级包访问到

### 历史数据查询
- **as_of 参数**: 所有查询端点支持历史数据查询
- **时间点查询**: 可以查看任意时间点的系统状态
- **历史暴露**: 查看特定时间点的暴露情况

### 更新的槽位计算逻辑
- **Rule 3**: 升级后所有依赖关系必须满足
- **Rule 4**: 升级集必须能够关闭暴露，且占用少于可用槽位

### 生态系统支持（继续）
- **plain**: MAJOR.MINOR.PATCH 格式
- **wren**: SemVer 格式，支持预发布和构建元数据
- **heron**: epoch!release[suffix] 格式
- **crane**: epoch:upstream[-revision] 格式

### 撤回和冻结（继续）
- **Yanks**: feed 可以撤回不应安装的发布
- **Freezes**: team/ops 可以冻结部署，冻结期间不产生升级

### 仪表盘（继续）
- 浏览器界面，支持 ops token 认证
- 显示摘要信息和暴露列表
- 支持生态系统过滤和历史数据查询

## 环境变量

- `DATABASE_URL` - 数据库连接字符串（默认：sqlite:///./exposure.db）
- `SECRET_KEY` - JWT 密钥（默认：your-secret-key-here）
- `DEBUG` - 调试模式（默认：false）