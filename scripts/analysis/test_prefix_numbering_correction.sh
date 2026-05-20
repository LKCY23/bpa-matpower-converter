#!/usr/bin/env bash
# test_prefix_numbering_correction.sh
# 测试编号前缀纠正逻辑是否正确工作

echo "========================================="
echo "BPA编号前缀纠正逻辑测试"
echo "========================================="
echo ""

echo "1. 提取所有baseKV > 1000kV的节点（编号前缀误解析）"
echo ""

awk '/^B[^a-z]/ {
    kv_field = substr($0, 14, 5)
    gsub(/ /, "", kv_field)
    if (kv_field ~ /^[0-9.]+$/) {
        kv_value = kv_field + 0
        if (kv_value > 1000) {
            # 提取编号前缀
            prefix = substr(kv_field, 1, 1)
            real_kv_text = substr(kv_field, 2)
            # 处理小数点开头
            if (real_kv_text ~ /^\./) {
                real_kv_text = "0" real_kv_text
            }
            real_kv = real_kv_text + 0

            count++
            if (count <= 30) {
                printf "节点: %-10s 原始: %-6s (%.1fkV) → 纠正: 前缀\"%s\" → %.1fkV\n",
                    substr($0, 6, 8), kv_field, kv_value, prefix, real_kv
            }
        }
    }
}
END {
    print "\n总节点数（baseKV > 1000kV）:", count
}' data/2016fd.dat

echo ""
echo "2. 统计纠正后的baseKV分布"
echo ""

awk '/^B[^a-z]/ {
    kv_field = substr($0, 14, 5)
    gsub(/ /, "", kv_field)
    if (kv_field ~ /^[0-9.]+$/) {
        kv_value = kv_field + 0

        # 应用纠正逻辑
        if (kv_value > 1000) {
            prefix = substr(kv_field, 1, 1)
            real_kv_text = substr(kv_field, 2)
            if (real_kv_text ~ /^\./) {
                real_kv_text = "0" real_kv_text
            }
            real_kv = real_kv_text + 0
            if (real_kv > 0 && real_kv <= 1000) {
                kv_value = real_kv
            }
        }

        # 统计纠正后的分布
        kv_rounded = sprintf("%.1f", kv_value)
        dist[kv_rounded]++
        total++
    }
}
END {
    print "纠正后baseKV分布（前20个）:"
    print ""
    n = asorti(dist, sorted)
    for (i=1; i<=min(20, n); i++) {
        kv = sorted[i]
        printf "%-8skV: %d节点\n", kv, dist[kv]
    }
    print "\n总节点数:", total
}
function min(a, b) {return a < b ? a : b}' data/2016fd.dat

echo ""
echo "========================================="
echo "测试完成"
echo "========================================="
echo ""
echo "预期结果："
echo "  - 编号前缀节点：从1230kV、2230kV等纠正为230kV、525kV等"
echo "  - 异常高压节点（>1000kV）：应减少到接近0"
echo "  - 纠正后baseKV：应在合理范围内（0-1000kV）"
echo ""