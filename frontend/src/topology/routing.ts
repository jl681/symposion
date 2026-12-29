import type { Round, RoutedMessage } from '../shared/model'

export interface Delivery {
  message: RoutedMessage
  to: string
}

// A hybrid opening has one message ID but two directed deliveries.
export function deliveries(round?: Round): Delivery[] {
  return round?.messages.flatMap(message =>
    message.recipient_ids.map(to => ({ message, to }))) ?? []
}

export function sourceOf(rounds: Round[], message: RoutedMessage) {
  const target = message.payload?.source_message ?? message.target_message_id
  if (!target) return
  for (const round of rounds) {
    const source = round.messages.find(m => m.id === target)
    if (source) return { round, source }
  }
}
