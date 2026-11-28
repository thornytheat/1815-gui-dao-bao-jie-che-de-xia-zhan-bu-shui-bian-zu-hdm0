import argparse
import json
from pathlib import Path
from .workflow import Session,wash_DEFAULT_INPUT,wash_DEFAULT_CLOCK
from .profile import wash_BASE_CAPACITY
from .tank_log.service import wash_export_plan


def wash_main(arguments=None):
    wash_command = argparse.ArgumentParser(description='业务单据复演')
    wash_command.add_argument('--source',type=Path,default=wash_DEFAULT_INPUT)
    wash_command.add_argument('--clock',type=Path,default=wash_DEFAULT_CLOCK)
    wash_actions = wash_command.add_subparsers(dest='command',required=True)
    for name in ('evidence','rejections'):
        wash_actions.add_parser(name)
    for name in ('plan','compare','export'):
        wash_task = wash_actions.add_parser(name)
        wash_task.add_argument('--capacity',type=int,default=wash_BASE_CAPACITY)
        wash_task.add_argument('--unavailable',action='append',default=[])
        if name=='export':
            wash_task.add_argument('destination',type=Path)
    wash_detail = wash_actions.add_parser('record')
    wash_detail.add_argument('reference')
    wash_config = wash_command.parse_args(arguments)
    try:
        session = Session(wash_config.source,wash_config.clock)
        if wash_config.command=='evidence':
            report=session.evidence()
        elif wash_config.command=='rejections':
            report=session.rejection_manifest()
        elif wash_config.command=='record':
            report=session.explain(wash_config.reference)
        elif wash_config.command=='plan':
            report=session.document(wash_config.capacity,wash_config.unavailable)
        elif wash_config.command=='compare':
            report=session.difference(wash_config.capacity,wash_config.unavailable)
        else:
            key,plan,_=session.preview(wash_config.capacity,wash_config.unavailable)
            wash_export=wash_export_plan(plan,key)
            wash_config.destination.write_bytes(wash_export.contents)
            report={'sha256':wash_export.sha256,'rows':wash_export.row_count,'file':str(wash_config.destination)}
    except (ValueError,KeyError,OSError) as wash_error:
        wash_command.exit(2,f'{wash_error}\n')
    print(json.dumps(report,ensure_ascii=False,allow_nan=False,indent=2))

if __name__=='__main__':
    wash_main()
