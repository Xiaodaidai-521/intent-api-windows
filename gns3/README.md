# GNS3 验证（替代 eNSP 手写 .topo）

本目录是意图网络项目从 eNSP 手写拓扑转向 GNS3 API 驱动拓扑的验证。

## 结论

本机 GNS3 3.0.6 REST API（v3）验证 **16/16 通过**（2026-12-02）：建项目、按坐标放节点、建连线、启动节点，坐标回读与节点状态全部核对一致。项目 ID 见 `verify-results.json`。

- 交换机 SW1 建在 (100,100)，PC1 (300,100)、PC2 (500,100)，回读坐标逐项一致
- 两条连线 SW1-PC1、SW1-PC2 均 201 创建，连线回读 count=2
- SW1 / PC1 / PC2 全部启动成功（204，status=started），控制台端口 5000 / 5001 / 5003

## 怎么跑

```bash
# 1. 起 GNS3 server（本机 127.0.0.1:3080，见 gns3_server.conf 做法）
# 2. 备好三个仿真器二进制并放进 PATH：dynamips、vpcs（>= 0.6.1）、ubridge
#    推荐来源：GNS3 官方 PPA（ppa:gns3/ppa）
# 3. 跑验证
python3 verify_gns3.py
```

注意：

- dynamips / vpcs / ubridge 三个二进制不随仓库提交，自行从 PPA 或官方 release 取
- Ubuntu 自带的 vpcs 0.5b2 太旧（GNS3 要求 >= 0.6.1），须用 PPA 的 0.8.5
- 验证只覆盖“建拓扑、放节点、连线、启动”这一层；把 GNS3 接入 server.py（替换 eNSP 路径）是下一步，不在本目录
- 华为 VRP 镜像不在仓库里，需自行准备；AP 无线场景在 GNS3 里没有对应仿真
