# macOS 打包与分发

`scripts/package-release.sh v0.1.0` 生成 ad hoc Universal DMG。可用 `STARTER_BUILD_NUMBER` 覆盖配置里的构建号。脚本校验挂载内容、Applications 安装链接、两架构切片、签名、构建机路径和 Debug 隔离，并生成 SHA-256 文件。重复运行保留各次独立候选。

首发由维护者手动指定版本并授权。按 [Core 发布流程](../RELEASE-TEMPLATE.md)审查实际生产提交、CI 和产物摘要。署名为 ad hoc 的包供验证，正式分发使用 Developer ID 与 Apple 公证。

如已获得分发授权，使用钥匙串中的 Developer ID Application 证书及现有 notarytool profile。配置 `STARTER_SIGN_IDENTITY` 和 `STARTER_NOTARY_PROFILE` 后显式执行 `scripts/package-release.sh --developer-id vX.Y.Z`。该模式启用 Hardened Runtime，向 Apple 提交构建好的 DMG，再附加和验证公证票据。凭据留在钥匙串。G2 验收使用 ad hoc，正式签名、公证、Gatekeeper 和安装由目标产品验证。

自动预发布是后续选配。双 SHA 授权、实际 `main` CI、来源验证、重复 tag 拒绝和制品校验仍适用。
