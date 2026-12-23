import asyncio
import runpy
import sys
import unittest
from pathlib import Path
from types import SimpleNamespace as NS
from unittest.mock import patch


class Plain:
    def __init__(self, text):
        self.text = text


class Chain:
    type = None

    def message(self, text):
        self.chain = [Plain(text)]
        return self


def register(*args, **kwargs):
    return lambda obj: obj


class StreamTest(unittest.TestCase):
    def test_send_can_start_before_request_hook(self):
        hooks = NS(command=register, on_llm_request=register, on_llm_response=register,
                   on_waiting_llm_request=register, on_decorating_result=register)
        modules = {'astrbot': NS(), 'astrbot.api': NS(AstrBotConfig=dict),
                   'astrbot.api.event': NS(filter=hooks, AstrMessageEvent=object, MessageChain=Chain),
                   'astrbot.api.star': NS(Context=object, Star=object, register=register),
                   'astrbot.api.message_components': NS(Plain=Plain),
                   'astrbot.api.provider': NS(LLMResponse=object, ProviderRequest=object)}
        with patch.dict(sys.modules, modules):
            module = runpy.run_path(str(Path(__file__).parents[1] / 'main.py'))
        cls = module['FavorPlugin']
        cleaner = module['StreamingCleaner']([r'\[好感度.*?\]'])
        tail = '正文' * 15
        self.assertEqual(cleaner.feed('甲[好感度上升]' + tail) + cleaner.flush(), '甲' + tail)
        plugin = cls.__new__(cls)
        plugin.clean_response = True
        plugin.config = {'clean_patterns': [r'\[好感度.*?\]']}

        async def run(early, enabled):
            plugin.config['clean_response'] = enabled
            extra, sent = {}, []
            async def send(gen, use_fallback=False):
                async for chain in gen:
                    sent.extend(c.text for c in chain.chain)
            event = NS(get_extra=extra.get, set_extra=extra.__setitem__, send_streaming=send)
            if hasattr(plugin, 'prepare_streaming_filter'):
                await plugin.prepare_streaming_filter(event)
            if not early:
                await plugin.install_streaming_filter(event, None)
            async def chunks():
                if early:
                    await plugin.install_streaming_filter(event, None)
                for text in ['算喜欢吧。', '[好感', '度上升]']:
                    yield Chain().message(text)
            await event.send_streaming(chunks(), True)
            return ''.join(sent)

        for early in (False, True):
            self.assertEqual(asyncio.run(run(early, False)), '算喜欢吧。[好感度上升]')
            self.assertEqual(asyncio.run(run(early, True)), '算喜欢吧。')
