# RFID实验室资产盘点系统

基于Python Flask开发的RFID实验室资产盘点系统，实现对实验室资产的精准盘点与动态监控。

## 功能特性

### 1. 资产管理
- **资产入库**：录入资产名称、型号、购入日期、位置并与RFID标签ID关联
- **资产列表**：查看所有资产，支持按状态和位置筛选
- **资产详情**：查看资产完整信息、生命周期日志、外借记录
- **资产外借**：登记资产外借，记录借用人信息和预计归还日期
- **资产归还**：处理资产归还，更新资产状态

### 2. 资产盘点
- **创建盘点任务**：按位置创建盘点任务
- **RFID扫描**：支持手持阅读器扫描标签，提供模拟扫描功能
- **自动对比**：系统自动将扫描到的标签ID与数据库中应在本房间的资产列表对比
- **差异报告**：生成缺失资产和异常新增资产的差异报告，支持打印

### 3. 位置管理
- **位置列表**：管理所有实验室位置
- **SVG平面图**：交互式楼层平面图，可视化显示资产位置
- **受限区域**：标记受限区域，资产未经授权离开将触发报警

### 4. RFID阅读器集成
- **串口通信**：支持通过串口与RFID读卡器通信
- **模拟功能**：提供模拟RFID扫描功能，便于开发测试
- **固定式阅读器**：持续监控受限区域，检测异常移动

### 5. 报警与通知
- **邮件报警**：固定式阅读器检测到资产未经授权离开规定区域时触发邮件报警
- **报警记录**：查看所有报警记录，标记已读状态
- **生命周期日志**：完整记录资产的所有操作历史

### 6. 用户管理
- **角色权限**：支持管理员和普通用户角色
- **登录认证**：安全的用户认证系统

## 技术栈

- **后端框架**：Python Flask 2.3.3
- **数据库**：MySQL (使用SQLAlchemy ORM)
- **前端框架**：Bootstrap 5.3
- **RFID通信**：pyserial (串口通信)
- **邮件服务**：Flask-Mail
- **模板引擎**：Jinja2

## 项目结构

```
rfid-asset-tracking/
├── app/
│   ├── __init__.py          # Flask应用初始化
│   ├── models.py            # 数据库模型定义
│   ├── routes/              # 路由模块
│   │   ├── main.py          # 主路由（仪表盘）
│   │   ├── auth.py          # 认证路由
│   │   ├── assets.py        # 资产管理路由
│   │   ├── inventory.py     # 盘点管理路由
│   │   ├── locations.py     # 位置管理路由
│   │   ├── logs.py          # 日志管理路由
│   │   └── api.py           # API接口（RFID通信）
│   ├── services/            # 服务模块
│   │   └── rfid_service.py  # RFID读卡器服务
│   └── templates/           # 模板文件
│       ├── base.html        # 基础布局
│       ├── index.html       # 仪表盘
│       ├── assets/          # 资产相关模板
│       ├── auth/            # 认证相关模板
│       ├── inventory/       # 盘点相关模板
│       ├── locations/       # 位置相关模板
│       └── logs/            # 日志相关模板
├── config.py                # 配置文件
├── run.py                   # 应用入口
├── requirements.txt         # Python依赖
└── .env.example             # 环境变量示例
```

## 数据库模型

系统包含以下数据模型：

| 模型 | 说明 |
|------|------|
| User | 用户（管理员/普通用户） |
| Location | 位置（实验室、仓库等） |
| RFIDReader | RFID阅读器（手持/固定） |
| RFIDTag | RFID标签 |
| Asset | 资产信息 |
| LifecycleLog | 资产生命周期日志 |
| BorrowRecord | 外借记录 |
| InventorySession | 盘点任务 |
| InventoryRecord | 盘点记录 |
| ScanRecord | RFID扫描记录 |
| Alert | 报警记录 |

## 安装部署

### 1. 环境要求

- Python 3.8+
- MySQL 5.7+
- 虚拟环境（推荐）

### 2. 安装步骤

1. 克隆项目并进入目录

2. 创建虚拟环境：
```bash
python -m venv venv
```

3. 激活虚拟环境：
```bash
# Windows
venv\Scripts\activate

# Linux/macOS
source venv/bin/activate
```

4. 安装依赖：
```bash
pip install -r requirements.txt
```

5. 创建数据库：
```sql
CREATE DATABASE rfid_asset_db CHARACTER SET utf8mb4 COLLATE utf8mb4_unicode_ci;
```

6. 配置环境变量：
```bash
cp .env.example .env
```

编辑 `.env` 文件，修改数据库连接信息等配置。

7. 初始化数据库：
```bash
flask init_db
```

8. 运行应用：
```bash
python run.py
```

应用将在 `http://localhost:5000` 运行。

### 3. 默认账号

| 用户名 | 密码 | 角色 |
|--------|------|------|
| admin | admin123 | 管理员 |
| user | user123 | 普通用户 |

## 使用说明

### 1. 资产入库流程

1. 以管理员身份登录
2. 点击"资产管理" → "资产入库"
3. 填写资产信息，选择RFID标签
4. 点击"保存资产"完成入库

### 2. 资产盘点流程

1. 点击"资产盘点" → "新建盘点"
2. 选择盘点位置，创建盘点任务
3. 点击"开始盘点"，系统加载该位置的所有资产
4. 使用RFID阅读器扫描标签，或点击"模拟扫描"生成测试数据
5. 提交扫描结果，系统自动对比
6. 完成盘点，生成差异报告

### 3. 楼层平面图

1. 点击"位置管理" → "查看平面图"
2. 点击房间区域查看位置详情
3. 点击彩色圆点查看资产详情
4. 支持缩放操作查看细节

### 4. 报警机制

- 当固定式阅读器检测到受限区域的资产离开时
- 系统自动记录报警并发送邮件通知
- 管理员可在"报警记录"中查看详情

## API接口

### RFID扫描接口

**POST** `/api/rfid/scan`

接收RFID阅读器扫描数据：

```json
{
    "reader_id": "FIXED_LAB_A",
    "tag_ids": ["E20000172211013218304715", "E20000172211013218304716"],
    "rssi_values": {
        "E20000172211013218304715": -45,
        "E20000172211013218304716": -52
    }
}
```

### 模拟扫描接口

**POST** `/api/rfid/mock/scan`

用于开发测试的模拟扫描接口。

## 配置说明

### 环境变量

| 变量名 | 说明 | 默认值 |
|--------|------|--------|
| FLASK_ENV | 运行环境 | development |
| SECRET_KEY | Flask密钥 | dev-key-12345 |
| DATABASE_URI | 数据库连接串 | mysql+pymysql://root:password@localhost/rfid_asset_db |
| RFID_SERIAL_PORT | RFID串口 | COM1 |
| RFID_BAUD_RATE | 波特率 | 9600 |
| MAIL_SERVER | 邮件服务器 | smtp.example.com |
| MAIL_PORT | 邮件端口 | 587 |
| MAIL_USERNAME | 邮件用户名 | noreply@example.com |
| MAIL_PASSWORD | 邮件密码 | password |
| ALERT_RECEIVERS | 报警接收邮箱 | admin@example.com |

## 扩展开发

### 接入真实RFID阅读器

1. 在 `app/services/rfid_service.py` 中实现 `RFIDService` 类
2. 配置 `.env` 中的 `RFID_SERIAL_PORT` 和 `RFID_BAUD_RATE`
3. 修改 `app/routes/api.py` 中的扫描逻辑

### 自定义楼层平面图

1. 编辑 `app/templates/locations/map.html` 中的SVG
2. 确保房间元素的 `id` 属性与数据库中 `Location` 表的 `svg_id` 字段一致
3. 配置位置的坐标参数

## 许可证

MIT License

## 贡献

欢迎提交 Issue 和 Pull Request。
