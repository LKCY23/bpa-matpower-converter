% Identify and analyze extreme KV ratio branches
% 207 branches with KV ratio > 50 causing voltage explosion

addpath(genpath('C:/Users/admin/Downloads/matpower8.1/matpower8.1'));
mpc = loadcase('G:/Large-scale Grid Power Flow Calculation Example Project/output/case2016fd_matpower_mvp.m');

fprintf('=== Extreme KV Ratio Branch Analysis ===\n\n');

% Identify all branches with KV ratio > 50
extreme_branches = [];
for i = 1:size(mpc.branch,1)
    fbus = mpc.branch(i,1);
    tbus = mpc.branch(i,2);
    fkv = mpc.bus(fbus,10);
    tkv = mpc.bus(tbus,10);

    if fkv > 0 && tkv > 0
        kv_ratio = max(fkv, tkv) / min(fkv, tkv);
        if kv_ratio > 50
            x_val = mpc.branch(i,4);
            ratio_val = mpc.branch(i,9);

            % Get bus names
            fbus_name = '';
            tbus_name = '';
            % Try to get names from bus data if available

            extreme_branches = [extreme_branches;
                i fbus tbus fkv tkv kv_ratio x_val ratio_val];

            fprintf('Branch %d: bus %d (%.1fkV) -> bus %d (%.1fkV)\n', i, fbus, fkv, tbus, tkv);
            fprintf('  KV ratio=%.1f, x=%.6f, ratio=%.4f\n', kv_ratio, x_val, ratio_val);
        end
    end
end

fprintf('\n=== Summary ===\n');
fprintf('Total extreme KV ratio (>50) branches: %d\n', size(extreme_branches,1));
fprintf('Impedance distribution:\n');
fprintf('  x < 0.001: %d\n', sum(extreme_branches(:,7) < 0.001));
fprintf('  x < 0.01: %d\n', sum(extreme_branches(:,7) < 0.01));
fprintf('  x < 0.1: %d\n', sum(extreme_branches(:,7) < 0.1));
fprintf('  x >= 0.1: %d\n', sum(extreme_branches(:,7) >= 0.1));

fprintf('\nKV ratio distribution:\n');
fprintf('  50-100: %d\n', sum(extreme_branches(:,6) >= 50 & extreme_branches(:,6) < 100));
fprintf('  100-200: %d\n', sum(extreme_branches(:,6) >= 100 & extreme_branches(:,6) < 200));
fprintf('  >= 200: %d\n', sum(extreme_branches(:,6) >= 200));

fprintf('\nVoltage level combinations:\n');
unique_kv_pairs = {};
for i = 1:size(extreme_branches,1)
    kv_pair = sprintf('%.1fkV-%.1fkV', extreme_branches(i,4), extreme_branches(i,5));
    if ~ismember(kv_pair, unique_kv_pairs)
        unique_kv_pairs{end+1} = kv_pair;
    end
end

% Count occurrences for each unique KV pair
for k = 1:length(unique_kv_pairs)
    kv_pair = unique_kv_pairs{k};
    count = 0;
    for i = 1:size(extreme_branches,1)
        this_pair = sprintf('%.1fkV-%.1fkV', extreme_branches(i,4), extreme_branches(i,5));
        if strcmp(this_pair, kv_pair)
            count = count + 1;
        end
    end
    fprintf('  %s: %d branches\n', kv_pair, count);
end

% Save to file for further analysis
save('G:/Large-scale Grid Power Flow Calculation Example Project/output/extreme_kv_branches.mat', 'extreme_branches');
fprintf('\nData saved to extreme_kv_branches.mat\n');