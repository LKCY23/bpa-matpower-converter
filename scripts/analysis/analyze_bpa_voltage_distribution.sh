#!/bin/bash
# analyze_bpa_voltage_distribution.sh
# 分析BPA原始数据文件中的节点电压等级分布

BPA_FILE="data/2016fd.dat"

echo "分析BPA文件：$BPA_FILE"
echo "统计节点电压等级分布..."

# 提取所有节点卡的电压等级（位置15-18，根据BPA格式规范）
grep -E "^B|^BS|^BQ|^BD|^BM" "$BPA_FILE" | \
awk '{
    # 提取电压等级（节点名后面的数值部分，包含小数点）
    # BPA格式：<卡类型> <节点名> <电压等级>. <分区> ...
    # 位置14-17是电压等级的整数部分

    line_len = length($0)
    if (line_len >= 18) {
        # 提取电压等级文本（尝试从节点名后提取）
        # 使用正则匹配：节点名后跟数值加小数点
        match($0, /[0-9]+\.[0-9]*\.[A-Z0-9]/)
        if (RSTART > 0) {
            # 提取匹配的电压值
            voltage_str = substr($0, RSTART, RLENGTH-2)
            # 去掉第二个小数点
            gsub(/\.[A-Z0-9]*$/, "", voltage_str)

            # 统计
            voltages[voltage_str]++
        }
    }
}
END {
    print "\n电压等级分布统计："
    print "电压(kV) | 数量"
    print "---------|------"
    for (v in voltages) {
        printf "%8s | %5d\n", v, voltages[v]
    }
}' | sort

echo "\n分析完成"