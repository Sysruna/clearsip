# Sysruna / clearsip

010 발신번호 변작 방지, AI 고지 인터럽트 잠금 및 DTMF 마스킹을 지원하는 음성/SIP 텔레포니 브리지(`:8798`)입니다.

[English README](./README.md) · [`llms.txt`](./llms.txt) · [`llms-full.txt`](./llms-full.txt) · [서비스 매니페스트](./manifest/sysruna-service.json) · [쇼케이스](https://www.sysruna.com/oss/clearsip?lang=ko)

## 핵심 기능
- 발신번호 변작 차단 및 AI 고지 완료 전 끼어들기 방지(Barge-in Lock)
- SIP/음성 브리지(LiveKit v1.8 · Pipecat WS) DTMF 시크릿 마스킹
- 원본 음성 및 자격증명 무보관(Zero Retention) 원칙

## 빠른 시작
```bash
git clone https://github.com/Sysruna/clearsip.git
```

## 생태계 호환성 및 라이선스
- **독립 실행 우선**: 다른 모듈 없이 단독으로 설치·실행·검증할 수 있습니다.
- **공통 계약**: Draft 2020-12 JSON Schema(`v0.2.2` 바이트 잠금) 및 RFC 9457 Problem Details 준수.
- **MSA 오케스트레이션**: [`Sysruna/ereon`](https://github.com/Sysruna/ereon) 뒤에 표준 HTTP/MCP 인터페이스로 연결됩니다.
- **라이선스 및 기여**: `Apache-2.0` (`git commit -s` DCO 1.1 서명 필수). 보안 제보: [`SECURITY.md`](./SECURITY.md) / `space@sysruna.com`.
