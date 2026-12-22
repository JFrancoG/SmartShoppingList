import Foundation

enum SharedErrorMessage {
    static func readMessage(for error: any Error) -> LocalizedStringResource {
        if let error = error as? SharedAPIError {
            switch error {
            case .configuration, .invalidInvitation:
                return message(for: error)
            case .server(_, let code, _, _, _) where [
                "invalid_session", "not_found", "invitation_expired", "invitation_revoked", "invitation_consumed",
                "group_access_restricted", "rate_limited", "client_update_required"
            ].contains(code):
                return message(for: error)
            default:
                break
            }
        }
        return "Could not refresh your shared data. Your saved access and draft are kept. Check your connection and try again."
    }

    static func message(for error: any Error) -> LocalizedStringResource {
        guard let error = error as? SharedAPIError else {
            return "The operation could not be completed. Pending data is kept; try again."
        }
        switch error {
        case .configuration:
            return "The group connection is not configured yet. You can prepare your draft manually."
        case .invalidInvitation:
            return "This invitation link is not valid for this app."
        case .requestTooLarge:
            return "The submission is too large. Review the draft before confirming it."
        case .transport, .invalidResponse:
            return "The result could not be confirmed. The original submission is kept so you can retry without duplicating products."
        case .server(_, let code, _, _, _):
            switch code {
            case "result_removed":
                return "This result was removed after account deletion. Refresh the list; the original operation will not be repeated."
            case "client_update_required":
                return "Update Smart List to continue using your account."
            case "administration_pending":
                return "A member must assume administration before adding or editing shared content."
            case "administration_already_assigned":
                return "This group already has an administrator. Refresh to see its current state."
            case "invalid_session": return "Your session has expired or been revoked. Sign in again with the same Apple Account."
            case "invalid_apple_credentials", "challenge_expired", "challenge_consumed":
                return "This sign-in attempt is no longer valid. Start signing in with Apple again."
            case "already_in_group": return "Your account already belongs to a group. Refresh to check its status."
            case "group_limit_reached":
                return "Your account has reached its group limit. Your current groups and draft are kept."
            case "group_access_restricted":
                return "Choose this as your free group or renew premium to use its shopping list. Your group and draft are kept."
            case "free_group_change_cooldown":
                return "The free group cannot be changed yet. Refresh to check when the next change is available."
            case "invalid_app_store_transaction":
                return "Apple could not verify this purchase. No premium access has been confirmed."
            case "transaction_account_mismatch", "transaction_already_bound":
                return "This purchase belongs to another app account. Sign in with its original account."
            case "subscription_unavailable":
                return "Subscription verification is unavailable. Your purchase is kept so you can try again."
            case "store_limit_reached":
                return "This group has reached its active store limit. Archive an empty store before adding or restoring another. Your draft is kept."
            case "pending_item_limit_reached":
                return "The destination store has reached its pending product limit. Buy or cancel products before trying again. Your changes are kept."
            case "store_archived":
                return "This store is archived. Ask the group administrator to restore it or choose another active store. Your changes are kept."
            case "store_not_empty":
                return "This store still has pending products. Buy or cancel them before archiving it."
            case "invitation_expired": return "The invitation has expired. Ask for a new link."
            case "invitation_revoked": return "The invitation has been revoked. Ask for a new link."
            case "invitation_consumed": return "Someone else has already used this invitation. Ask for a new link."
            case "not_found": return "The resource is unavailable or you do not have access. Refresh and try again."
            case "creator_required": return "Only the person who created the group can manage invitations."
            case "administrator_required": return "Only the current administrator can perform this action. Refresh the group."
            case "transfer_recipient_required": return "Only the chosen member can accept or decline this transfer."
            case "transfer_required": return "Transfer administration to another member before leaving the group."
            case "closure_confirmation_required": return "You are now the last member. Refresh and confirm closing the group before leaving."
            case "transfer_not_pending": return "This transfer is no longer pending. Refresh group management before continuing."
            case "transfer_pending": return "There is already a pending transfer. Withdraw it before choosing another member."
            case "invalid_transfer_recipient": return "Choose another current member of this group. Refresh the member list."
            case "idempotency_key_reused", "item_conflict":
                return "The submission has a conflict. Refresh and review the data before confirming again."
            case "invalid_request", "body_too_large": return "Review the form data before submitting it again."
            case "rate_limited": return "Too many attempts. Wait a moment before retrying."
            default: return "The service is currently unavailable. Pending data is kept so you can retry."
            }
        }
    }
}
