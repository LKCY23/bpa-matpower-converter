% Validate impedance distribution after threshold fix
% Compare before and after impedance changes

addpath(genpath('C:/Users/admin/Downloads/matpower8.1/matpower8.1'));
mpc = loadcase('G:/Large-scale Grid Power Flow Calculation Example Project/output/case2016fd_matpower_mvp.m');

fprintf('=== Impedance Distribution After Fix ===\n\n');

% Check impedance distribution
x_values = mpc.branch(:,4);
fprintf('Impedance X distribution:\n');
fprintf('  min_x = %.6f\n', min(abs(x_values)));
fprintf('  x < 0.01: %d branches (should be ~0)\n', sum(abs(x_values) < 0.01));
fprintf('  x < 0.1: %d branches\n', sum(abs(x_values) < 0.1));
fprintf('  median_x = %.4f\n', median(abs(x_values)));

% Check KV ratio distribution after fix
fprintf('\nKV ratio distribution:\n');
kv_ratio_count = 0;
extreme_kv_count = 0;
for i = 1:size(mpc.branch,1)
    fbus = mpc.branch(i,1);
    tbus = mpc.branch(i,2);
    fkv = mpc.bus(fbus,10);
    tkv = mpc.bus(tbus,10);
    if fkv > 0 && tkv > 0
        kv_ratio = max(fkv, tkv) / min(fkv, tkv);
        if kv_ratio > 1.5
            kv_ratio_count = kv_ratio_count + 1;
        end
        if kv_ratio > 50
            extreme_kv_count = extreme_kv_count + 1;
            x_val = mpc.branch(i,4);
            fprintf('  Branch %d: KV ratio=%.1f, x=%.4f\n', i, kv_ratio, x_val);
        end
    end
end
fprintf('  KV ratio > 1.5: %d branches\n', kv_ratio_count);
fprintf('  KV ratio > 50: %d branches\n', extreme_kv_count);

% Compare with original values
fprintf('\n=== Comparison with Original (Before Fix) ===\n');
fprintf('Original min_x: 0.0001\n');
fprintf('Original x<0.01: 4789 branches\n');
fprintf('Original x<0.001: 1185 branches\n');
fprintf('After fix min_x: %.6f\n', min(abs(x_values)));
fprintf('After fix x<0.01: %d branches\n', sum(abs(x_values) < 0.01));

% Test NR convergence
fprintf('\n=== NR Test ===\n');
opt = mpoption('verbose', 0, 'out.all', 0, 'pf.alg', 'NR');
results = runpf(mpc, opt);
fprintf('success = %d\n', results.success);
fprintf('iterations = %d\n', results.iterations);
fprintf('Vm range: %.4f - %.4f\n', min(results.bus(:,8)), max(results.bus(:,8)));

if results.success == 1
    fprintf('\n✓ CONVERGENCE SUCCESS!\n');
    fprintf('Bus count: %d (target: 11639)\n', size(mpc.bus,1));
    fprintf('Iteration count: %d (target: <20)\n', results.iterations);
else
    fprintf('\n✗ Still not converging\n');
    fprintf('Need to try higher threshold or additional fixes\n');
end