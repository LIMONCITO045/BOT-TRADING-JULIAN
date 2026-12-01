class AgenteError(Exception):
    pass


class DataError(AgenteError):
    pass


class MarketUnavailable(AgenteError):
    pass


class RateLimited(MarketUnavailable):
    pass


class StaleData(AgenteError):
    pass


class LLMUnavailable(AgenteError):
    pass


class LLMAuthError(AgenteError):
    pass


class LLMInvalidResponse(AgenteError):
    pass


class InsufficientFunds(AgenteError):
    pass


class OrderRejected(AgenteError):
    pass
