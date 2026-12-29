"""原画布最小化改造；--check 只读检查，--apply 修改并回读验证。"""
import json
import pathlib
import sys

sys.path.insert(0, 'C:/Users/33423/AppData/Local/hermes/cache/scratch')
from canvas_client import call

ROOT = pathlib.Path(__file__).parent
PROJECT = 'IehN_DIrJ0kXudl7ZIYCj'
P = 'giftbox-v1-'
RULES = P + 'global-rules'
BOX, SLEEVE = P + 'box', P + 'sleeve'
PRODUCTS = [P + 'product-' + x for x in 'abc']
ASSEMBLY = P + 'assembly'
OPEN, CLOSED = P + 'master-open', P + 'master-closed'
# ponytail: 复用现有节点 ID，不重建画布；七张成片兼任参考，不额外生成母版。
SHOTS = [
    ('01', '01', '合盖展示腰封', [BOX, SLEEVE],
     '4:3 横向商业商品摄影。同款礼盒完全合盖，套好一条定制腰封，前上方约 35–45 度展示正面设计与包裹方式。准确还原盒型、材质、颜色、腰封图案与原文。简洁背景，保留自然阴影，主体完整。只展示包装外观：不打开、不透明化盒体，不出现任何盒内产品，不把产品摆在盒外。'),
    ('02', '02', '开盒展示完整组合', [BOX, *PRODUCTS, ASSEMBLY],
     '4:3 横向，展示同一礼盒打开后的完整组装效果。按开盒组装锁定单，把产品 A/B/C 的规定数量、朝向与相对位置装入盒内，保持真实尺寸、内托、分隔与填充关系。俯视略带角度，清楚看见所有随盒产品。各组内多张图片只是同一产品的不同参考，不增加数量。产品必须留在礼盒内，不拆成单品陈列。此图不展示腰封：不要套着、悬空或放在盒旁，也不添加腰封图案。'),
    ('03', '03', '盒内组合细节', [BOX, *PRODUCTS, ASSEMBLY, OPEN],
     '4:3 横向，拍摄开盒礼盒内部的组合细节，而非单个产品上架照。沿用已确认开盒参考的数量、位置、朝向与填充方式，近距离展示产品之间的组合关系、内托、材质和装盒层次。画面保留明确的盒内壁、内托以及相邻产品，证明内容仍装在同一礼盒里。不得把任一产品取出、孤立成单品主图或替换 A/B/C。此图不展示任何腰封。'),
    ('06', '04', '手捧合盖礼盒', [BOX, SLEEVE, CLOSED],
     '4:3 横向，一双自然的人手捧着同一款完全合盖的礼盒，定制腰封主设计朝镜头，不遮挡关键文字。沿用合盖参考中的盒型、颜色、腰封位置与方向，手指数量和受力自然，礼盒与手的比例依据实际尺寸。背景简洁柔和，仅保留必要的手腕。只展示礼盒外观：不能开盖、透视或在盒外出现内装产品。'),
    ('07', '05', '合盖礼盒场景', [BOX, SLEEVE, CLOSED],
     '4:3 横向，将同一款合盖且套好定制腰封的礼盒放进符合赠礼场合的环境，盒型、颜色、腰封与合盖参考一致。赠礼场合：[待填写]；环境／季节：[待填写]。少量外部道具从属于主体，不被误认为随盒商品。不得自行指定未提供的节日或主题。礼盒保持完全关闭，不展示内装产品，不把 A/B/C 放在场景中。'),
    ('08', '06', '礼盒尺寸图（无腰封）', [BOX],
     '4:3 横向，只展示礼盒本体及真实尺寸，不展示腰封、不展示内装产品。以合盖盒体的清晰角度分别标注真实外部长、宽、高和单位，箭头与方向准确对应，文字不遮挡盒体。不把内尺寸当外尺寸，不从照片估算数值，不自行换算单位。真实数值仍缺失或为 [待填写] 时先补充资料再生成。背景干净，不添加产品功效或营销文案。'),
    ('09', '07', '腰封设计平面', [P + 'sleeve-info', P + 'sleeve-image-1'],
     '4:3 横向画面中完整平放展示已提供的腰封设计原稿，保持设计原有长宽比例，必要时以留白适配横向画幅，不能拉伸原稿。精确保留原版式、图案、颜色及所有定制文字；不再设计、不翻译、不补写文字。仅展示腰封平面，不出现礼盒、产品、手或上盒效果。不猜测刀模、出血、折线；此图仅是商品详情展示，不是印厂生产文件。要求完全保真时直接使用原始高清设计稿。'),
]
REMOVED = [P + key + suffix for key in ['master-open', 'master-closed', 'shot-04', 'shot-05']
           for suffix in ['-prompt', '-config']]


def read(full=False):
    r = call('canvas_apply_ops', {'ops': []}) if full else call('canvas_get_state')
    assert r.get('ok'), r
    s = r['result']
    assert s.get('projectId') == PROJECT, '当前不是要优化的画布，停止修改。'
    return s


def verify(s):
    nodes = {n['id']: n for n in s['nodes']}
    expected_ids = {P + 'shot-' + old + '-config' for old, *_ in SHOTS}
    assert {n['id'] for n in s['nodes'] if n['type'] == 'config' and n['id'].startswith(P)} == expected_ids
    assert not set(REMOVED) & nodes.keys()
    for old, number, title, refs, _ in SHOTS:
        cid = P + 'shot-' + old + '-config'
        cfg = nodes[cid]
        assert cfg['title'] == number + '｜生成：' + title
        assert cfg['metadata']['size'] == '4:3'
        assert cfg['metadata'].get('composerContent') == ''
        assert cfg['metadata']['count'] == 1 and cfg['metadata']['batchEnabled'] is False
        incoming = {e['fromNodeId'] for e in s['connections'] if e['toNodeId'] == cid}
        expected = set(refs) | {RULES, P + 'shot-' + old + '-prompt'}
        assert incoming == expected, (number, incoming ^ expected)
        # ponytail: 检查实际入边与展开后的成员，不只检查显示标题。
        resources = set(incoming)
        resources.update(n['id'] for n in s['nodes'] if n.get('metadata', {}).get('groupId') in incoming)
        if number not in ['02', '03']:
            assert not any(i.startswith(tuple(PRODUCTS)) for i in resources)
            assert ASSEMBLY not in resources and OPEN not in resources
        if number in ['02', '03', '06']:
            assert not any(i.startswith(SLEEVE) for i in resources)
            assert CLOSED not in resources
        if number == '07':
            assert BOX not in resources and OPEN not in resources and CLOSED not in resources
    assert all(e['fromNodeId'] in nodes and e['toNodeId'] in nodes for e in s['connections'])
    print(json.dumps({'verified': True, 'outputs': 7, 'ratio': '4:3', 'nodes': len(nodes),
                      'connections': len(s['connections']),
                      'routing': [{'number': n, 'title': t, 'sources': refs} for _, n, t, refs, _ in SHOTS]}, ensure_ascii=False))


if '--apply' in sys.argv:
    s = read(full=True)
    backup = ROOT / '7图优化前.json'
    if not backup.exists():
        backup.write_text(json.dumps(s, ensure_ascii=False, indent=2), encoding='utf-8')
    nodes = {n['id']: n for n in s['nodes']}
    assert all(nodes[P + 'shot-' + old + '-config']['metadata'].get('status') != 'loading' for old, *_ in SHOTS)
    assert all(nodes[i].get('metadata', {}).get('status') != 'loading' for i in REMOVED if i in nodes)
    targets = {P + 'shot-' + old + '-config' for old, *_ in SHOTS} | set(REMOVED)
    ops = [{'type': 'delete_connections', 'ids': [e['id'] for e in s['connections'] if e['toNodeId'] in targets]},
           {'type': 'delete_node', 'ids': [i for i in REMOVED if i in nodes]}]

    def update(key, title=None, content=None, **patch):
        op = {'type': 'update_node', 'id': P + key}
        if title is not None:
            patch['title'] = title
        if patch:
            op['patch'] = patch
        if content is not None:
            op['metadata'] = {'content': content}
        ops.append(op)

    update('overview', '定制腰封礼盒｜7 图横向测试版',
           '只做 7 张，全部 4:3 横向。\n01 合盖腰封 → 02 开盒完整组合 → 03 盒内组合细节 → 04 手捧合盖礼盒 → 05 合盖场景 → 06 无腰封尺寸图 → 07 腰封平面。\n产品 A/B/C 只用于开盒图的装盒组合，不生成任何单品上架图。\n先填五组真实素材与开盒组装单，按 01→07 测试。01/02 的合格结果直接作为后续参考，不额外生成母版。\n各配置只读取必要素材；图中不要腰封的，不连接腰封。空素材不会程序级阻断生图，请先检查。')
    update('global-rules', '共用约束｜4:3 横向，按场景取材',
           '全部输出 4:3 横向、单张、真实商业摄影；只依据本配置实际连接的素材与拍摄任务，不索取或脑补未连接素材。\n产品 A/B/C 仅在开盒完整组合、盒内组合细节两张图中出现，且始终装在礼盒内部；不生成任何单品上架图。\n合盖图不能透视盒内或把产品摆在盒外；不展示腰封的图不能新增腰封或复制其图案。\n同款可见的盒型、颜色、材质、尺寸及腰封设计保持一致，图片角度不代表商品数量；不得虚构赠品或商品信息。\n原稿文字与定制姓名必须准确，不改写、不翻译。尺寸只用已确认真实数值，缺数值先补充。无水印、无额外营销标题。\n[待填写] 不是事实。参考图只用于已明确的外观或摆位，不覆盖原始规格。')
    update('assembly', '开盒组装锁定单｜仅供 02/03 使用')
    update('master-guide', 'B｜复用前两张成片，不额外生图',
           '先生成 01 合盖图和 02 开盒图；验收合格后，将结果分别放入下方两个参考位置。\n合盖参考只连手捧和合盖场景；开盒参考只连盒内组合细节。\n参考组本身不接到任何生成配置，避免开盒、闭盒或腰封信息串线。\n删除了原有两个额外母版生成配置，本测试只保留七个出图配置。')
    update('master-group', '已确认参考｜复用 01 合盖 / 02 开盒')
    update('master-open', '放入 02 合格开盒图｜仅供 03 参考')
    update('master-closed', '放入 01 合格合盖图｜仅供 04/05 参考')
    update('shots-guide', 'C｜只输出 7 张，全部 4:3 横向',
           '01 合盖腰封｜02 开盒完整组合｜03 盒内组合细节｜04 手捧合盖礼盒｜05 合盖场景｜06 礼盒尺寸（无腰封）｜07 腰封平面。\n产品素材只接 02/03；腰封只接 01/04/05/07。\n第 03 张是盒内组合近景，不是 A/B/C 的单品照片。\n各行按编号逐次生成，连线不自动执行队列；未填齐真实素材前不生图。')
    update('usage', '测试方式｜七张，不多跑母版',
           '填写真实素材与开盒组装锁定单。先做 01 合盖、02 开盒，确认后分别把图片放入对应参考位，再做 03–07。\n02/03 不展示腰封；06 只画无腰封礼盒与真实尺寸；07 只用腰封平面原稿及设计说明。\n03 必须保留盒内组合关系，不把产品取出或拍成单品。\n场景信息直接填在 05 拍摄任务卡，不向合盖图传入整张产品组装单。\n资料有变时，只重跑受影响的配置；不启用元素组随机组合批量处理。')
    for i, (old, number, title, refs, body) in enumerate(SHOTS):
        key = 'shot-' + old
        y = 600 + i * 680
        update(key + '-prompt', number + '｜' + title + '｜拍摄任务', body,
               position={'x': 3400, 'y': y})
        update(key + '-config', number + '｜生成：' + title, position={'x': 4100, 'y': y})
        ops.append({'type': 'update_node', 'id': P + key + '-config', 'metadata':
                    {'size': '4:3', 'count': 1, 'batchEnabled': False, 'composerContent': '',
                     'prompt': '只执行本节点已连接的拍摄任务与必要素材，生成单张 4:3 横向商品图。'}})
        for source in [*refs, RULES, P + key + '-prompt']:
            ops.append({'type': 'connect_nodes', 'fromNodeId': source, 'toNodeId': P + key + '-config'})
    result = call('canvas_apply_ops', {'ops': ops})
    assert result.get('ok'), result
    ROOT.joinpath('7图当前完整快照.json').write_text(json.dumps(result['result'], ensure_ascii=False, indent=2), encoding='utf-8')
    verify(read())
else:
    verify(read())
