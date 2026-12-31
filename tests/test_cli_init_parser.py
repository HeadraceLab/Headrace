"""cli_init_parser: the arguments of headrace init, --no-proposals among them (stream init-paths)."""
import argparse

from headrace.cli_init_parser import _add_init_args


def test_init_takes_no_proposals():
    parser = argparse.ArgumentParser()
    _add_init_args(parser.add_subparsers(dest="command"))
    assert parser.parse_args(["init", "--no-proposals"]).no_proposals is True
    assert parser.parse_args(["init"]).no_proposals is False
