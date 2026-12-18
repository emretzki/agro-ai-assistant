# Copilot Studio ve Microsoft 365 Copilot entegrasyonu

Bu klasör, Python servisini Copilot Studio'daki bir agent'a araç (tool) olarak bağlamak içindir. Böylece aynı RAG ve fiyat mantığı Teams ve Microsoft 365 Copilot içinden de kullanılabilir.

## Mimari

```
Teams / M365 Copilot
        │
  Copilot Studio agent ──(custom connector)──► FastAPI /chat (Azure Container Apps)
        │                                          │
  Power Automate flow                     Azure OpenAI + Azure AI Search + SQLite fiyat DB
  (örn. fiyat alarmı maili)
```

## Adımlar

1. **Servisi yayınla.** Proje kök dizininde:
   ```bash
   az containerapp up --name agro-ai-assistant --resource-group rg-agro-ai \
     --location westeurope --source . --ingress external --target-port 8000 \
     --env-vars LLM_PROVIDER=azure AZURE_OPENAI_ENDPOINT=... AZURE_OPENAI_API_KEY=secretref:aoai-key
   ```
2. **Connector'ı oluştur.** `agro-connector.swagger.json` içindeki `host` alanına Container App adresini yaz. Power Apps → Custom connectors → *Import an OpenAPI file* ile içe aktar. Güvenlik için API Management veya Entra ID kimlik doğrulaması ekle.
3. **Copilot Studio agent'ı.** Yeni agent oluştur → *Tools* → *Add a tool* → connector'ı ve `askAgroAssistant` işlemini seç. Agent talimatı:
   > Kullanıcı ürün kalitesi, depo kabul kuralları, tedarikçi onayı, depolama ya da hal fiyatı sorarsa askAgroAssistant aracını çağır ve cevabı kaynaklarıyla birlikte aynen ilet.
4. **Power Automate aksiyonu (opsiyonel).** "Fiyat %10'dan fazla değişirse satın alma ekibine mail at" gibi bir flow'u agent'a ikinci araç olarak ekle.
5. **Yayınla.** *Channels* → Microsoft Teams ve Microsoft 365 Copilot.

## Neden iki katman?

- **Copilot Studio:** hızlı kurulum, Teams ve M365 dağıtımı, düşük kod. İş birimlerinin kendi agent'larını kurmasına imkân verir.
- **Python servisi (Foundry):** chunking, hibrit arama, guardrail, değerlendirme ve maliyet takibi üzerinde tam kontrol.

Kurumsal senaryoda bu ikisi birbirini tamamlar: ağır mantık kodda kalır, kullanıcı deneyimi Copilot tarafında olur.
