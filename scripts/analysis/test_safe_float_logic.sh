#!/usr/bin/env bash
# test_safe_float_logic.sh
# 测试_safe_float的strip()逻辑

echo "测试strip()逻辑："
echo ""

# 测试字符串strip()行为
test_str1=" 6.30G "
test_str2=" 6.3 T "
test_str3="  6.3 "

echo "原始字符串:"
echo "  str1=\"$test_str1\""
echo "  str2=\"$test_str2\""
echo "  str3=\"$test_str3\""

echo ""
echo "Python strip()行为（应该只去除首尾空格，不去除中间字母）："
echo "  str1.strip()=\"6.30G\"（首尾空格去除，中间G保留）"
echo "  str2.strip()=\"6.3 T\"（首尾空格去除，中间T保留）"
echo "  str3.strip()=\"6.3\"（首尾空格去除）"

echo ""
echo "float()解析行为："
echo "  float(\"6.30G\") → ValueError（包含字母G）"
echo "  float(\"6.3 T\") → ValueError（包含字母T）"
echo "  float(\"6.3\") → 6.3（成功）"

echo ""
echo "_safe_float预期返回值："
echo "  str1 → default=110.0（解析失败）"
echo "  str2 → default=110.0（解析失败）"
echo "  str3 → 6.3（解析成功）"

echo ""
echo "但实际MATPOWER case中："
echo "  很多节点baseKV=6.3，而BPA节点卡位置14-18是\"6.30G\"或\"6.3 T\""
echo "  这不符合预期！"

echo ""
echo "可能的原因："
echo "  1. Python strip()行为与我理解不同？"
echo "  2. 有其他代码逻辑处理这种情况？"
echo "  3. 从其他位置解析了这些值？"

echo ""
echo "建议："
echo "  检查是否有节点卡位置14-18确实是\"  6.3 \"（只有空格，不含字母）"